import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from gamelab.api import create_app
from gamelab.curation import curate_dataset, redact
from gamelab.domain import Action, CampaignSpec
from gamelab.engine import compare_runs
from gamelab.models import commercial_model, local_endpoint
from gamelab.scoring import score_run
from gamelab.security import SecurityError, safe_artifact, validate_target
from gamelab.store import Store
from gamelab.vision import compare_images


class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root, database_url="")
        self.client = TestClient(create_app(self.store))

    def tearDown(self):
        self.client.close(); self.temp.cleanup()

    def account(self, name):
        response = self.client.post("/api/register", json={"email": name+"@914labs.test", "password": "correct-test-password-914"})
        self.assertEqual(response.status_code, 201, response.text)
        return {"Authorization": "Bearer " + response.json()["token"]}

    def test_auth_password_and_logout(self):
        self.assertEqual(self.client.get("/api/projects").status_code, 401)
        headers = self.account("alice")
        with self.store.connection() as db:
            row = db.execute("SELECT password FROM users").fetchone()
            self.assertNotIn("correct-test", row["password"])
        self.assertEqual(self.client.get("/api/me", headers=headers).status_code, 200)
        self.assertEqual(self.client.post("/api/login", json={"email":"alice@914labs.test", "password":"wrong-password-914"}).status_code, 401)
        self.client.post("/api/logout", headers=headers)
        self.assertEqual(self.client.get("/api/me", headers=headers).status_code, 401)

    def test_tenants_cannot_read_or_write_each_others_campaigns(self):
        a, b = self.account("a"), self.account("b")
        project = self.client.post("/api/projects", headers=a, json={"name":"Private game"}).json()
        request = {"project_id":project["id"],"target_id":"delivery-lab","steps":0}
        run = self.client.post("/api/campaigns", headers=a, json=request)
        self.assertEqual(run.status_code, 202)
        run_id = run.json()["id"]
        self.assertEqual(self.client.get("/api/projects", headers=b).json(), [])
        self.assertEqual(self.client.get("/api/campaigns/"+run_id, headers=b).status_code, 404)
        self.assertEqual(self.client.post("/api/campaigns", headers=b, json=request).status_code, 422)
        self.assertEqual(self.client.get(f"/api/campaigns/{run_id}/artifacts/report.json",headers=b).status_code,404)

    def test_arbitrary_url_and_unknown_target_rejected(self):
        a=self.account("owner")
        project=self.client.post("/api/projects",headers=a,json={"name":"game"}).json()
        self.assertEqual(self.client.post("/api/campaigns",headers=a,json={"project_id":project["id"],"target_id":"metadata-service"}).status_code,422)
        for url in ["http://169.254.169.254/", "http://100.67.202.121:11434/", "file:///etc/passwd", "http://127.0.0.1:80/", "http://user:pass@127.0.0.1:9151/", "https://example.org/"]:
            with self.subTest(url=url), self.assertRaises(SecurityError):
                validate_target(url,{"http://127.0.0.1:9151"})

    def test_artifact_escape_and_symlink(self):
        root=self.root/"runs";root.mkdir();outside=self.root/"secret";outside.write_text("private")
        (root/"link").symlink_to(outside)
        for value in ["../secret","link","/etc/passwd"]:
            with self.subTest(value=value),self.assertRaises(SecurityError):safe_artifact(root,value)

    def test_queue_claim_exactly_once_and_recovery_not_reexecution(self):
        project=self.store.create_project("tenant",{"name":"game"})
        rid=self.store.enqueue("tenant",project["id"],{"url":"unused"})
        with ThreadPoolExecutor(max_workers=4) as executor:
            claimed=list(executor.map(lambda _:self.store.claim(),range(4)))
        self.assertEqual(sum(x is not None for x in claimed),1)
        with self.store.connection() as db:db.execute("UPDATE campaigns SET lease=? WHERE id=?",(time.time()-1,rid))
        self.assertIsNone(self.store.claim())
        self.assertEqual(self.store.campaigns("tenant")[0]["status"],"interrupted")

    def test_unverified_knowledge_excluded_and_review_audited(self):
        key=self.store.add_knowledge("a",{"text":"AI thinks bike is stuck"})
        self.assertEqual(self.store.knowledge("a"),[])
        with self.assertRaises(ValueError):self.store.review_knowledge("a",key,"verified",[],"reviewer")
        with self.assertRaises(ValueError):self.store.review_knowledge("b",key,"verified",["report.json"],"reviewer")
        self.store.review_knowledge("a",key,"false_positive",["recording.webm"],"reviewer")
        self.assertEqual(self.store.knowledge("a")[0]["state"],"false_positive")
        self.assertEqual(self.store.knowledge("b"),[])

    def test_untested_categories_do_not_receive_scores(self):
        result=score_run([{"checks":[{"category":"stability","name":"load","passed":True,"evidence":"s.png"}]}],[],["stability","playability"],85)
        self.assertEqual(result["categories"]["stability"]["score"],100)
        self.assertIsNone(result["categories"]["playability"]["score"])
        self.assertEqual(result["release_readiness"]["status"],"insufficient_coverage")

    def test_release_blocked_by_reproduced_high_severity_defect(self):
        checks=[{"category":"stability","name":"load","passed":True,"evidence":"s.png"}]
        result=score_run([{"checks":checks}],[{"status":"confirmed","severity":"high"}],["stability"],85)
        self.assertEqual(result["release_readiness"]["status"],"blocked")

    def test_dataset_rights_and_verification_gate(self):
        manifest=curate_dataset([{"id":"unverified","state":"quarantined","messages":[{"role":"user","content":"hello"}]}],self.root/"dataset")
        self.assertEqual(manifest["counts"]["train"],0)
        self.assertFalse(manifest["training_ready"])
        self.assertEqual(manifest["rejected"],["unverified"])

    def test_dataset_keeps_game_in_one_split_and_redacts(self):
        rows=[{"id":str(i),"state":"verified","training_eligible":True,"rights":"commercial_approved","reviewed_by":"owner","evidence":["report.json"],"game":"Bangui Biker","messages":[{"role":"user","content":f"case {i} token=secret-value-long email a@example.com"}]} for i in range(3)]
        manifest=curate_dataset(rows,self.root/"dataset")
        self.assertEqual(sum(x>0 for x in manifest["counts"].values()),1)
        text="".join(p.read_text() for p in (self.root/"dataset").glob("*.jsonl"))
        self.assertNotIn("secret-value",text);self.assertNotIn("a@example.com",text)

    def test_commercial_registry_rejects_nitrogen(self):
        with self.assertRaises(ValueError):commercial_model("nvidia/NitroGen")
        self.assertTrue(commercial_model("nvidia/Qwen3.8-27B-NVFP4")["commercial_allowed"])

    def test_models_only_connect_through_loopback(self):
        with self.assertRaises(ValueError):local_endpoint("https://paid-cloud.example/v1")
        local_endpoint("http://127.0.0.1:8000/v1")

    def test_model_action_cannot_execute_code_or_host_commands(self):
        for action in [{"kind":"evaluate","selector":"fetch('/secrets')"},{"kind":"key","key":"Meta+Q"},{"kind":"wait","milliseconds":999999}]:
            with self.assertRaises(ValueError):Action.model_validate(action)

    def test_visual_diff_is_observation_and_handles_dimensions(self):
        from PIL import Image
        a,b=self.root/"a.png",self.root/"b.png"
        Image.new("RGB",(10,10),"white").save(a);Image.new("RGB",(10,10),"black").save(b)
        diff=compare_images(a,b)
        self.assertEqual(diff["classification"],"observation");self.assertEqual(diff["changed_fraction"],1)
        Image.new("RGB",(20,20)).save(b)
        self.assertEqual(compare_images(a,b)["status"],"incompatible_dimensions")

    def test_chess_rules_oracle_catches_illegal_move_and_checkmate(self):
        from gamelab.chess import validate_position
        import chess
        result=validate_position(chess.STARTING_FEN,["e2e5"])
        self.assertFalse(result["moves"][0]["legal"])
        mate=validate_position(chess.STARTING_FEN,["f2f3","e7e5","g2g4","d8h4"])
        self.assertTrue(mate["checkmate"])

    def test_security_headers_and_disabled_payments(self):
        response=self.client.get("/api/health")
        self.assertEqual(response.headers["x-frame-options"],"DENY")
        self.assertIn("script-src 'self'",response.headers["content-security-policy"])
        self.assertEqual(response.json()["payments"],"disabled")


if __name__=="__main__":unittest.main()
