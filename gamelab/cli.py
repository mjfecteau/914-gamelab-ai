from __future__ import annotations

import argparse
import json
import os
import platform
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

from .domain import CampaignSpec, now
from .security import resolve_target, validate_target
from .store import Store


def worker(once=False):
    store = Store()
    active = {"process": None, "job": None}
    def stop_worker(signum, frame):
        process = active["process"]
        job = active["job"]
        if process and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        if job:
            store.finish(job["tenant"], job["id"], {"classification": "worker_interrupted", "reason": "operator stopped worker"}, "interrupted")
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, stop_worker)
    signal.signal(signal.SIGINT, stop_worker)
    while True:
        job = store.claim()
        if not job:
            if once:
                return
            time.sleep(2); continue
        run_id = job["id"]
        active["job"] = job
        work = store.root / "jobs"; work.mkdir(exist_ok=True)
        path = work / (run_id + ".json")
        path.write_text(json.dumps(job["spec"]))
        os.chmod(path, 0o600)
        try:
            target = resolve_target(job["spec"].get("target_id", ""))
            if job["spec"]["url"] != target["url"]:
                raise ValueError("Queued URL no longer matches the operator-approved target")
            log = (work / (run_id + ".log")).open("w")
            with log:
                process = subprocess.Popen([sys.executable, "-m", "gamelab", "run", str(path),
                    "--origin", target["origin"], "--trusted-first-party", "--run-id", run_id,
                    "--output", str(store.root / "runs")], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                active["process"] = process
                try:
                    process.wait(timeout=1200)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL); process.wait()
                    raise RuntimeError("Campaign exceeded the 20-minute wall-clock limit")
            report = store.root / "runs" / run_id / "report.json"
            if process.returncode or not report.is_file():
                raise RuntimeError("Worker failed; inspect local job log. No game defect inferred.")
            result = json.loads(report.read_text())
            store.finish(job["tenant"], run_id, result, result["status"])
            for finding in result["findings"]:
                # Confirmed executable assertions are retained as machine-verified evidence; historical prose stays quarantined.
                store.add_knowledge(job["tenant"], {**finding, "id": run_id + "-" + finding["id"], "run": run_id},
                                    "verified" if finding["status"] == "confirmed" else "quarantined")
        except Exception as error:
            store.finish(job["tenant"], run_id, {"error": str(error), "classification": "worker_failure"}, "failed")
        active.update(process=None, job=None)
        if once:
            return


def main():
    parser = argparse.ArgumentParser(prog="gamelab")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve"); serve.add_argument("--port", type=int, default=9140)
    run = commands.add_parser("run"); run.add_argument("manifest"); run.add_argument("--origin", required=True)
    run.add_argument("--trusted-first-party", action="store_true"); run.add_argument("--output", default="data/runs"); run.add_argument("--run-id")
    work = commands.add_parser("worker"); work.add_argument("--once", action="store_true")
    replay = commands.add_parser("replay"); replay.add_argument("report"); replay.add_argument("--output", default="data/replays"); replay.add_argument("--trusted-first-party", action="store_true")
    compare = commands.add_parser("compare"); compare.add_argument("previous"); compare.add_argument("current")
    doctor = commands.add_parser("doctor")
    native = commands.add_parser("native-tuktuk", help="Run the trusted first-party Mac native benchmark")
    native.add_argument("--app", type=Path, required=True)
    native.add_argument("--manifest", type=Path, default=Path("configs/crazy-tuktuk-native.json"))
    native.add_argument("--output", type=Path, required=True)
    native.add_argument("--trusted-first-party", action="store_true")
    pairs = commands.add_parser("fix-benchmark", help="Verify repeated private native fix evidence and seal a test-only benchmark")
    pairs.add_argument("--pair", nargs=2, action="append", required=True, metavar=("MANIFEST", "SHA256"))
    pairs.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "serve":
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(), host="127.0.0.1", port=args.port)
    elif args.command == "worker":
        worker(args.once)
    elif args.command == "run":
        from .engine import run_campaign
        spec = CampaignSpec.model_validate_json(Path(args.manifest).read_text())
        result = run_campaign(spec, Path(args.output), {args.origin}, args.run_id, args.trusted_first_party)
        print(json.dumps({"id": result["id"], "status": result["status"], "findings": len(result["findings"]),
                          "gate": result["scores"]["release_readiness"]["status"]}))
        if result["status"] == "incomplete":
            raise SystemExit(2)
    elif args.command == "replay":
        from .engine import run_campaign
        original = json.loads(Path(args.report).read_text())
        spec = CampaignSpec.model_validate(original["spec"])
        actions = original["attempts"][0]["actions"]
        spec.setup = [__import__("gamelab.domain", fromlist=["Action"]).Action.model_validate(a["action"]) for a in actions]
        spec.steps = 0
        result = run_campaign(spec, Path(args.output), {f"{__import__('urllib.parse', fromlist=['urlsplit']).urlsplit(spec.url).scheme}://{__import__('urllib.parse', fromlist=['urlsplit']).urlsplit(spec.url).netloc}"}, trusted_first_party=args.trusted_first_party)
        print(json.dumps({"id": result["id"], "status": result["status"], "replayed_actions": len(actions)}))
    elif args.command == "compare":
        from .engine import compare_runs
        print(json.dumps(compare_runs(json.loads(Path(args.previous).read_text()), json.loads(Path(args.current).read_text())), indent=2))
    elif args.command == "native-tuktuk":
        from .native_tuktuk import run_benchmark
        result = run_benchmark(args.app, args.manifest, args.output, args.trusted_first_party)
        print(json.dumps({"status": result["status"], "findings": len(result["findings"]),
                          "visual_cases_pending_review": result["visual_cases_pending_review"],
                          "report": str(args.output / "report.html")}))
        if result["status"] != "passed_configured_checks":
            raise SystemExit(2)
    elif args.command == "fix-benchmark":
        from .fix_pairs import build_fix_benchmark
        print(json.dumps(build_fix_benchmark(args.pair, args.output), indent=2))
    else:
        import importlib.metadata
        import shutil
        print(json.dumps({"os": platform.system(), "arch": platform.machine(), "python": sys.version,
                          "tools": {x: shutil.which(x) for x in ["docker", "nvidia-smi", "stockfish", "clamscan"]},
                          "public_deployment": False, "untrusted_execution": False}, indent=2))
