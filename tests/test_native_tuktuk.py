import json
import tempfile
import unittest
from pathlib import Path

from gamelab.native_tuktuk import (
    CONTRACTS, RECOVERY, evaluate_payload, load_spec, make_review_queue,
    run_benchmark, summarize,
)


class NativeTukTukTests(unittest.TestCase):
    def route(self, **changes):
        return {"seconds": 45.1, "distance": 100, "delivered": 1, "money": 400,
                "meanMs": 16.7, "p95Ms": 19.4, "samples": 2400,
                "checks": ["pickup observed: True", "completed fare: True"], **changes}

    def test_teleported_contract_fare_cannot_establish_driven_delivery(self):
        checks = evaluate_payload("delivery", self.route(delivered=0, money=100))
        by_name = {c["name"]: c for c in checks}
        self.assertFalse(by_name["naturally driven fare completed"]["passed"])
        self.assertFalse(by_name["naturally driven fare pays money"]["passed"])

    def test_zero_exit_and_driving_distance_do_not_establish_fare_completion(self):
        checks = evaluate_payload("delivery", self.route(delivered=0, checks=["pickup observed: True", "completed fare: False"]))
        self.assertGreater(sum(not c["passed"] for c in checks), 0)

    def test_nonfinite_metrics_cannot_pass(self):
        with self.assertRaises(ValueError):
            evaluate_payload("delivery", self.route(p95Ms=float("nan")))

    def test_boolean_or_fractional_counts_are_not_measurements(self):
        for value in [True, 1.5, -1]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                evaluate_payload("delivery", self.route(delivered=value))

    def test_missing_contracts_are_not_healthy_controls(self):
        with self.assertRaises(ValueError):
            evaluate_payload("contracts", {"passed": CONTRACTS[:-1], "failed": [], "success": True})

    def test_duplicate_assertion_cannot_replace_missing_coverage(self):
        with self.assertRaises(ValueError):
            evaluate_payload("contracts", {"passed": CONTRACTS[:-1] + [CONTRACTS[0]], "failed": [], "success": True})

    def test_native_summary_cannot_hide_failed_check(self):
        with self.assertRaises(ValueError):
            evaluate_payload("contracts", {"passed": CONTRACTS[:-1], "failed": CONTRACTS[-1:], "success": True})

    def test_complete_recovery_reports_real_failure(self):
        checks = evaluate_payload("recovery", {"passed": RECOVERY[:-1], "failed": RECOVERY[-1:], "success": False})
        self.assertEqual(sum(not c["passed"] for c in checks), 1)

    def test_harness_failure_never_confirms_game_defect(self):
        attempts = [{"suite": "delivery", "status": "incomplete", "checks": [{"name": "fare", "passed": False}]}] * 2
        result = summarize(attempts, {"suites": ["delivery"], "repeats": 2})
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["findings"], [])

    def test_one_failure_among_two_runs_remains_observation(self):
        attempts = [{"suite": "delivery", "status": "failed_checks", "checks": [{"name": "fare", "passed": False}]},
                    {"suite": "delivery", "status": "passed", "checks": [{"name": "fare", "passed": True}]}]
        result = summarize(attempts, {"suites": ["delivery"], "repeats": 2})
        self.assertEqual(result["findings"][0]["status"], "observation")
        self.assertEqual(result["findings"][0]["reproduction"]["failed"], 1)

    def test_numeric_pass_does_not_approve_visual_label_or_training(self):
        queue = make_review_queue([{"suite": "recovery", "repeat": 1, "status": "passed",
                                    "images": [{"path": "/tmp/image.png", "sha256": "abc"}]}], {"sha256": "build"})
        self.assertIsNone(queue[0]["defect"])
        self.assertFalse(queue[0]["reviewed"])
        self.assertFalse(queue[0]["training_eligible"])
        self.assertEqual(queue[0]["split"], "unassigned")

    def test_related_repeated_frames_stay_in_same_family(self):
        attempts = [{"suite": "recovery", "repeat": n, "images": [{"path": f"/tmp/{n}.png", "sha256": str(n)}]} for n in [1, 2]]
        queue = make_review_queue(attempts, {"sha256": "build"})
        self.assertEqual(queue[0]["family_id"], queue[1]["family_id"])

    def test_native_host_execution_requires_explicit_trust(self):
        with self.assertRaises(ValueError):
            run_benchmark(Path("untrusted.app"), Path("missing.json"), Path("missing-output"))

    def test_manifest_cannot_remove_failed_suite_from_required_coverage(self):
        spec = json.loads(Path("configs/crazy-tuktuk-native.json").read_text())
        spec["suites"] = ["contracts"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec.json"
            path.write_text(json.dumps(spec))
            with self.assertRaises(ValueError):
                load_spec(path)


if __name__ == "__main__":
    unittest.main()
