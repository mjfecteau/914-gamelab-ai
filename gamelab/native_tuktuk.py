"""Bounded operator-only runner for the first-party Crazy TukTuk Mac player.

This is deliberately separate from the public browser worker. It never accepts
uploaded executables or arbitrary command flags, changes game sources, or trains.
"""
from __future__ import annotations

import fcntl
import hashlib
import html
import json
import math
import os
import platform
import plistlib
import re
import signal
import subprocess
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageStat


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

SUITES = {
    "contracts": {"flag": "--contracts", "report": "runtime-contracts.json", "scope": "native_physics_and_mission_fixtures"},
    "recovery": {"flag": "--pace-recovery-tests", "report": "recovery-tests.json", "scope": "native_recovery_fixtures"},
    "delivery": {"flag": "--qa", "report": "runtime-benchmark.json", "scope": "naturally_driven_fixed_route"},
}
CONTRACTS = [
    "three-point suspension finds road",
    "recovery returns to clear road instead of monument",
    "throttle accelerates physical chassis", "braking reduces speed",
    "brake continues into reverse", "moving handbrake and steering enter drift",
    "arcade hop imparts vertical velocity", "vehicle lands after hop",
    "solid wall stops continuous chassis collider",
    "actual proximity pickup and boarding depart",
    "actual destination proximity pays fare", "destination cannot pay twice",
    "pause freezes mission timer", "resume restores simulation",
    "simultaneous mobile steer and accelerate mapping", "mobile drift mapping",
    "runtime shift timeout shows results", "restart clears mission state",
    "restart restores passengers to their stops", "follow camera remains finite and close",
]
RECOVERY = [
    "a disturbed chassis returns upright without the recover key",
    "throttle resumes useful motion after a disturbed pose",
    "slow throttle climbs and leaves a solid 20cm sidewalk",
    "sidewalk traversal stays upright and retains drive",
    "steering remains useful when the nose is stopped against a wall",
    "unsticking steering preserves the solid wall boundary",
    "reverse pulls the chassis away from a blocked nose",
    "hydraulic input still produces a real airborne stunt",
    "cornering hydraulic stunt lands upright and accelerates away",
    "full steering at 16m/s keeps the physical chassis upright",
    "fast turn at 16m/s permits a controlled reverse exit",
    "full steering at 26m/s keeps the physical chassis upright",
    "fast turn at 26m/s permits a controlled reverse exit",
    "recovery preserves continuous solid pedestrian collisions",
]
ERRORS = re.compile(r"^.*(?:\b[A-Za-z]*Exception:|Shader error|Assertion failed|already being yielded).*$", re.M)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def load_spec(path: Path) -> dict:
    spec = json.loads(path.read_text())
    if spec.get("game") != "Crazy TukTuk" or spec.get("schema_version") != 1:
        raise ValueError("Only the versioned Crazy TukTuk benchmark is supported")
    if spec.get("suites") != list(SUITES) or spec.get("required_coverage") != list(SUITES):
        raise ValueError("All three native suites are required, once each, in order")
    for field, lo, hi in [("repeats", 2, 3), ("timeout_seconds", 60, 240),
                          ("width", 640, 1920), ("height", 480, 1200)]:
        if type(spec.get(field)) is not int or not lo <= spec[field] <= hi:
            raise ValueError(f"Invalid {field}")
    return spec


def build_identity(app: Path) -> dict:
    app = app.resolve(strict=True)
    if app.suffix != ".app":
        raise ValueError("A local Mac .app is required")
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    if info.get("CFBundleExecutable") != "Crazy TukTuk":
        raise ValueError("Expected the first-party Crazy TukTuk executable")
    entries = []
    for root, directories, files in os.walk(app, followlinks=False):
        if any((Path(root) / d).is_symlink() for d in directories):
            raise ValueError("Symlinked app directories are not accepted")
        for name in sorted(files):
            path = Path(root) / name
            if path.is_symlink() or path.stat().st_flags & 0x40000000:
                raise ValueError("Build contains symlinks or cloud placeholders; no implicit download")
            entries.append({"path": str(path.relative_to(app)), "bytes": path.stat().st_size,
                            "sha256": sha256(path)})
    entries.sort(key=lambda x: x["path"])
    return {"path": str(app), "bundle_identifier": info.get("CFBundleIdentifier"),
            "bundle_version": info.get("CFBundleVersion"), "files": entries,
            "sha256": digest(entries), "bytes": sum(x["bytes"] for x in entries),
            "source_build_parity": "not_verified_no_embedded_source_commit_assumed"}


def active_players() -> list[str]:
    result = subprocess.run(["/bin/ps", "-axo", "pid=,comm="], capture_output=True, text=True, timeout=10)
    if result.returncode:
        raise RuntimeError("Cannot inspect active players; native execution needs process-inventory access")
    return [line.strip() for line in result.stdout.splitlines()
            if "/Contents/MacOS/Crazy TukTuk" in line]


def check(name, passed, actual, expected=True):
    return {"name": name, "passed": bool(passed), "actual": actual, "expected": expected}


def evaluate_payload(suite: str, payload: dict) -> list[dict]:
    """Missing/ambiguous reports are harness failures, never healthy controls."""
    if not isinstance(payload, dict):
        raise ValueError("Report must be an object")
    if suite != "delivery":
        passed, failed = payload.get("passed"), payload.get("failed")
        expected = CONTRACTS if suite == "contracts" else RECOVERY
        if not isinstance(passed, list) or not isinstance(failed, list):
            raise ValueError("Native assertion arrays are missing")
        names = passed + failed
        if any(type(x) is not str for x in names) or Counter(names) != Counter(expected):
            raise ValueError("Native assertion coverage does not match the frozen benchmark")
        if type(payload.get("success")) is not bool or payload["success"] != (not failed):
            raise ValueError("Inconsistent native success flag")
        return [check(name, name in passed, name in passed) for name in expected]
    numbers = ["seconds", "distance", "delivered", "money", "meanMs", "p95Ms", "samples"]
    if any(type(payload.get(k)) not in (int, float) or not math.isfinite(payload[k]) for k in numbers):
        raise ValueError("Route metrics are missing or nonfinite")
    if any(type(payload[k]) is not int or payload[k] < 0 for k in ["delivered", "money", "samples"]):
        raise ValueError("Route counts must be nonnegative integers")
    if not isinstance(payload.get("checks"), list) or not all(isinstance(x, str) for x in payload["checks"]):
        raise ValueError("Route observations are missing")
    return [
        check("45-second route completed", payload["seconds"] >= 44, payload["seconds"], ">=44 seconds"),
        check("physical driving distance", payload["distance"] >= 10, payload["distance"], ">=10 metres"),
        check("naturally driven fare completed", payload["delivered"] >= 1, payload["delivered"], ">=1 delivery"),
        check("naturally driven fare pays money", payload["delivered"] >= 1 and payload["money"] > 0,
              {"money": payload["money"], "delivered": payload["delivered"]}, "delivery>=1 and money>0"),
        check("native pickup observation", "pickup observed: True" in payload["checks"], payload["checks"]),
        check("native completion observation", "completed fare: True" in payload["checks"], payload["checks"]),
        check("valid frame-time sample", payload["samples"] >= 30 and payload["meanMs"] > 0 and payload["p95Ms"] > 0,
              {k: payload[k] for k in ["samples", "meanMs", "p95Ms"]}),
    ]


def image_evidence(directory: Path) -> list[dict]:
    images = []
    for path in sorted(directory.glob("*.png")):
        with Image.open(path) as image:
            image.load()
            rgb = image.convert("RGB")
            stats = ImageStat.Stat(rgb)
            images.append({"path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size,
                           "width": image.width, "height": image.height,
                           "channel_stddev": stats.stddev,
                           "nonuniform": max(stats.stddev) > 1,
                           "meaning": "capture_integrity_only_not_semantic_visual_quality"})
    return images


def run_attempt(app: Path, spec: dict, suite: str, number: int, root: Path) -> dict:
    directory = root / f"{suite}-{number}"
    directory.mkdir(mode=0o700)
    command = [str(app / "Contents/MacOS/Crazy TukTuk"), SUITES[suite]["flag"],
               "--capture-dir", str(directory), "-screen-width", str(spec["width"]),
               "-screen-height", str(spec["height"]), "-screen-fullscreen", "0",
               "-logFile", str(directory / "player.log")]
    attempt = {"suite": suite, "repeat": number, "started": now(), "command": command,
               "scope": SUITES[suite]["scope"], "checks": [], "errors": [], "images": [],
               "status": "incomplete", "payload": None, "exit_code": None}
    start = time.monotonic()
    with (directory / "startup.log").open("w") as stream:
        process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            attempt["exit_code"] = process.wait(timeout=spec["timeout_seconds"])
        except subprocess.TimeoutExpired:
            attempt["errors"].append("native_suite_timeout")
        finally:
            # Stop only this runner's child group; never target unrelated players/jobs.
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
    attempt["wall_seconds"] = time.monotonic() - start
    logs = []
    for filename in ["player.log", "startup.log"]:
        path = directory / filename
        if path.is_file():
            attempt.setdefault("evidence", []).append({"path": str(path), "sha256": sha256(path)})
            logs.append(path.read_text(errors="replace"))
    if not (directory / "player.log").is_file():
        attempt["errors"].append("native_player_log_missing")
    attempt["runtime_errors"] = list(dict.fromkeys(ERRORS.findall("\n".join(logs))))[:30]
    if attempt["runtime_errors"]:
        attempt["errors"].append("native_runtime_exception_or_shader_error")
    report = directory / SUITES[suite]["report"]
    try:
        payload = json.loads(report.read_text())
        attempt["checks"] = evaluate_payload(suite, payload)
        attempt["payload"] = payload
        attempt.setdefault("evidence", []).append({"path": str(report), "sha256": sha256(report)})
        failed = any(not c["passed"] for c in attempt["checks"])
        expected_exit = 2 if suite != "delivery" and failed else 0
        if attempt["exit_code"] != expected_exit:
            attempt["errors"].append("native_exit_does_not_match_report")
        attempt["images"] = image_evidence(directory)
        expected_images = 0 if suite == "contracts" else 6 if suite == "recovery" else 3
        if len(attempt["images"]) != expected_images or any(not x["nonuniform"] for x in attempt["images"]):
            attempt["errors"].append("missing_or_blank_captures")
        attempt["status"] = "incomplete" if attempt["errors"] else "failed_checks" if failed else "passed"
    except (OSError, ValueError, TypeError, KeyError) as error:
        attempt["errors"].append(f"report_invalid:{type(error).__name__}:{error}")
    write_json(directory / "attempt.json", attempt)
    return attempt


def summarize(attempts: list[dict], spec: dict) -> dict:
    findings, coverage = [], {}
    for suite in spec["suites"]:
        group = [a for a in attempts if a["suite"] == suite]
        complete = [a for a in group if a["status"] in {"passed", "failed_checks"}]
        coverage[suite] = {"attempted": len(group), "complete": len(complete),
                           "required": spec["repeats"], "scope": SUITES[suite]["scope"]}
        names = sorted({c["name"] for a in complete for c in a["checks"] if not c["passed"]})
        for name in names:
            failing = [a for a in complete if any(c["name"] == name and not c["passed"] for c in a["checks"])]
            findings.append({"id": digest({"suite": suite, "check": name})[:24], "suite": suite, "title": name,
                             "status": "reproduced_check_failure" if len(failing) >= 2 else "observation",
                             "reproduction": {"attempted": len(group), "valid_attempts": len(complete), "failed": len(failing)},
                             "evidence": [e for a in failing for e in a.get("evidence", [])],
                             "root_cause": "not_established", "human_reviewed": False})
    incomplete = any(c["complete"] != c["required"] for c in coverage.values())
    return {"coverage": coverage, "findings": findings,
            "status": "incomplete" if incomplete else "failed_checks" if findings else "passed_configured_checks",
            "release_certification": False}


def make_review_queue(attempts: list[dict], identity: dict) -> list[dict]:
    """No native numeric outcome is silently promoted to a visual ground truth."""
    queue = []
    for attempt in attempts:
        for image in attempt["images"]:
            queue.append({"id": digest({"build": identity["sha256"], "image": image["sha256"]})[:24],
                          "game": "Crazy TukTuk", "build_sha256": identity["sha256"],
                          "family_id": f"{identity['sha256']}:{attempt['suite']}",
                          "suite": attempt["suite"], "repeat": attempt["repeat"],
                          "image": image["path"], "image_sha256": image["sha256"],
                          "prompt": "Inspect this Crazy TukTuk screenshot for visible rendering or UI problems. "
                                    "Normal arcade styling and unusual camera angles are not defects by themselves. "
                                    "Report visible evidence and uncertainty; do not infer mission success from one image.",
                          "defect": None, "reviewed": False, "confirmed_label": None,
                          "training_eligible": False, "rights": "needs_review", "split": "unassigned"})
    return queue


def render_report(report: dict) -> str:
    esc = lambda value: html.escape(str(value))
    rows = "".join(f"<tr><td>{esc(a['suite'])} / {a['repeat']}</td><td>{esc(a['status'])}</td>"
                   f"<td>{sum(c['passed'] for c in a['checks'])}/{len(a['checks'])}</td>"
                   f"<td>{a['wall_seconds']:.1f}s</td><td>{esc('; '.join(a['errors']))}</td></tr>" for a in report["attempts"])
    pictures = "".join(f'<figure><img src="{esc(Path(i["path"]).relative_to(Path(report["directory"]))) }" '
                       f'alt="{esc(a["suite"])} capture"><figcaption>{esc(a["suite"])} / '
                       f'{esc(Path(i["path"]).name)}</figcaption></figure>' for a in report["attempts"] for i in a["images"])
    failures = "".join(f"<li>{esc(f['suite'])}: {esc(f['title'])} — {esc(f['status'])}</li>" for f in report["findings"])
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>Crazy TukTuk benchmark</title>
<style>body{{font:16px system-ui;max-width:1100px;margin:40px auto;padding:0 20px;background:#111923;color:#edf2f7}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:12px;text-align:left;border-bottom:1px solid #52606d}}
section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:15px}}figure{{margin:0}}img{{width:100%}}a{{color:#83d8ff}}</style>
<h1>Crazy TukTuk · native benchmark</h1><p>{esc(report['created'])} · {esc(report['status'])}</p>
<p>Mac native execution · {esc(report['spec']['width'])} × {esc(report['spec']['height'])} requested · {esc(report['spec']['repeats'])} repetitions.
No model training or cloud rental. Source/build parity is unverified; exact app bytes are hashed.</p>
<table><tr><th>Suite / repeat</th><th>Result</th><th>Checks passed</th><th>Wall time</th><th>Harness errors</th></tr>{rows}</table>
<h2>Findings</h2><ul>{failures or '<li>No failed checks in completed suites.</li>'}</ul>
<p>Fixture-based deliveries and naturally driven routes are separate. Screenshots await human visual review;
capture integrity does not establish art quality. No phone performance, save/load or whole-game certification.</p>
<h2>Native captures</h2><section>{pictures}</section>
<p><a href="report.json">Complete evidence report</a> · <a href="visual-review.jsonl">Pending visual review cases</a></p>
<footer>Developed by <a href="https://914labs.dev/">914 Labs</a></footer></html>'''


def run_benchmark(app: Path, manifest: Path, output: Path, trusted_first_party=False) -> dict:
    if not trusted_first_party:
        raise ValueError("Native host execution requires --trusted-first-party; customer builds are unsupported")
    if platform.system() != "Darwin":
        raise ValueError("This native adapter requires macOS; other platforms are unqualified")
    spec = load_spec(manifest)
    app = app.resolve(strict=True)
    output = output.resolve()
    if output == app or app in output.parents:
        raise ValueError("Evidence must be outside the preserved app bundle")
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    with Path("/private/tmp/914-gamelab-crazy-tuktuk.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if active_players():
            raise RuntimeError("A Crazy TukTuk player is already running; it will not be interrupted")
        identity = build_identity(app)
        write_json(output / "build-manifest.json", identity)
        report = {"created": now(), "directory": str(output), "spec": spec,
                  "runner_sha256": sha256(Path(__file__)),
                  "manifest_sha256": sha256(manifest), "build_sha256": identity["sha256"],
                  "environment": {"os": platform.platform(), "architecture": platform.machine(),
                                  "execution": "trusted_first_party_native_host", "physical_phone": False},
                  "attempts": [], "model_baseline": {"status": "not_run", "cases_evaluated": 0,
                  "reason": "No qualified model endpoint or reviewed visual labels selected"},
                  "training_started": False, "cloud_spend": 0, "limitations": spec["limits"]}
        try:
            for suite in spec["suites"]:
                for number in range(1, spec["repeats"] + 1):
                    print(f"Running {suite} {number}/{spec['repeats']}", flush=True)
                    attempt = run_attempt(app, spec, suite, number, output)
                    report["attempts"].append(attempt)
                    report.update(summarize(report["attempts"], spec))
                    write_json(output / "report.json", report)
                    print(f"{suite} {number}: {attempt['status']}", flush=True)
        finally:
            report.update(summarize(report["attempts"], spec))
            # Catch app modification during the campaign, including a concurrent rebuild.
            report["build_unchanged"] = identity["sha256"] == build_identity(app)["sha256"]
            if not report["build_unchanged"]:
                report["status"] = "incomplete"
            review = make_review_queue(report["attempts"], identity)
            (output / "visual-review.jsonl").write_text("".join(json.dumps(row) + "\n" for row in review))
            report["visual_cases_pending_review"] = len(review)
            write_json(output / "report.json", report)
            (output / "report.html").write_text(render_report(report))
    return report


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=Path("configs/crazy-tuktuk-native.json"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trusted-first-party", action="store_true")
    args = parser.parse_args()
    def interrupted(signum, frame):
        raise KeyboardInterrupt("Native benchmark interrupted")
    signal.signal(signal.SIGTERM, interrupted)
    result = run_benchmark(args.app, args.manifest, args.output, args.trusted_first_party)
    print(json.dumps({"status": result["status"], "findings": len(result["findings"]),
                      "report": str(args.output / "report.html")}))
    raise SystemExit(0 if result["status"] == "passed_configured_checks" else 2)


if __name__ == "__main__":
    main()
