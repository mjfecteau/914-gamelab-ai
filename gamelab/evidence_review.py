"""Prepare evidence-backed review cases without approving labels or training rights."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from .curation import local_bytes
from .domain import digest, now


class EvidenceIndex:
    def __init__(self, timeout_seconds=10):
        self.cache = {}
        self.timeout_seconds = timeout_seconds

    def reference(self, path: Path) -> dict:
        path = path.absolute()
        key = str(path)
        if key in self.cache:
            return self.cache[key]
        if not path.is_file() or not local_bytes(path):
            result = {"path": key, "status": "missing_or_not_local", "sha256": None}
        else:
            # File-provider reads can block even with no dataless flag. Never
            # report an interrupted hash as verification of the full artifact.
            try:
                process = subprocess.run([sys.executable, "-c", "import hashlib,json,sys; h=hashlib.sha256(); n=0\nwith open(sys.argv[1],'rb') as f:\n for b in iter(lambda:f.read(1048576),b''): h.update(b); n+=len(b)\nprint(json.dumps({'sha256':h.hexdigest(),'bytes':n}))", key],
                    capture_output=True, text=True, timeout=self.timeout_seconds, check=True)
                result = {"path": key, "status": "bytes_hashed", **json.loads(process.stdout)}
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError, OSError, ValueError):
                result = {"path": key, "status": "read_unavailable_or_timed_out", "sha256": None}
        self.cache[key] = result
        return result

    def read_text(self, path: Path):
        if not path.is_file() or not local_bytes(path):
            return None
        try:
            result = subprocess.run([sys.executable, '-c', "import sys\nwith open(sys.argv[1],'rb') as f: b=f.read(64000001)\nif len(b)>64000000: raise ValueError('Evidence text exceeds intake limit')\nsys.stdout.buffer.write(b)", str(path)],
                capture_output=True, timeout=self.timeout_seconds, check=True)
            return result.stdout.decode('utf-8')
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError, OSError, UnicodeError):
            self.cache[str(path.absolute())] = {'path': str(path.absolute()), 'status': 'read_unavailable_or_timed_out', 'sha256': None}
            return None


def pending_case(game: str, title: str, source_kind: str, proposed_label: str, evidence: list[dict], **details) -> dict:
    return {
        "id": digest({"game": game, "title": title, "kind": source_kind, "details": details})[:24],
        "family_id": digest({"game": game.casefold(), "scenario": title.casefold()})[:24],
        "game": game, "title": title, "source_kind": source_kind, "proposed_label": proposed_label,
        "review_status": "pending", "human_reviewed": False, "reviewed_by": None,
        "confirmed_label": None, "training_eligible": False, "rights": "needs_review",
        "split": "unassigned", "evidence": evidence, **details,
    }


def game_name(root: str) -> str:
    name = Path(root).name.casefold()
    return {"welcome to bangui": "Bangui Biker", "project latern": "Blood & Crown Chess",
            "crazy toktok bangui": "Crazy TukTuk", "build bangui": "Mixed 914 game history",
            "centrafrique seven regions": "Centrafrique: Seven Regions"}.get(name, "Unclassified game history")


def runtime_cases(root: Path, index: EvidenceIndex):
    cases, excluded = [], []
    locations = ["outputs/detector-benchmark/runs", "outputs/game-benchmarks/runs", "data/runs"]
    seen = {}
    for location in locations:
        for path in sorted((root / location).glob("*/report.json")):
            if not local_bytes(path):
                excluded.append({"source": str(path), "reason": "not_locally_readable"}); continue
            text = index.read_text(path)
            if text is None:
                excluded.append({'source': str(path), 'reason': 'read_unavailable_or_timed_out'}); continue
            report = json.loads(text)
            attempts = report.get("attempts", [])
            if report.get("status") != "completed" or len(attempts) < 2 or any(a.get("harness_error") or a.get("agent_failures") for a in attempts):
                excluded.append({"source": str(path), "reason": "incomplete_or_degraded_execution"}); continue
            by_name = {}
            for attempt in attempts:
                for check in attempt.get("checks", []):
                    by_name.setdefault((check["name"], check["category"]), {})[attempt["number"]] = check
            spec = report["spec"]
            for (title, category), by_attempt in by_name.items():
                checks = list(by_attempt.values())
                passed = sum(c["passed"] for c in checks)
                label = "healthy_control" if passed == len(checks) else "defect_candidate" if passed == 0 else "inconclusive"
                if len(checks) < 2:
                    label = "inconclusive"
                signature = digest({"game": spec["game"], "build": spec.get("build_sha256") or spec["version"],
                    "title": title, "category": category, "expected": checks[0]["expected"],
                    "results": sorted(digest({"passed": c["passed"], "actual": c["actual"]}) for c in checks)})
                if signature in seen:
                    seen[signature]["additional_equivalent_reports"].append(index.reference(path)); continue
                evidence = [index.reference(path)]
                for check in checks:
                    relative = Path(check["evidence"])
                    artifact = (path.parent / relative).resolve()
                    if not artifact.is_relative_to(path.parent.resolve()):
                        evidence.append({"status": "invalid_artifact_path", "sha256": None}); continue
                    evidence.append(index.reference(artifact))
                for attempt in attempts:
                    for name in ["inputs.json", "logs.json"]:
                        evidence.append(index.reference(path.parent / f"attempt-{attempt['number']}" / name))
                    if attempt.get("video"):
                        artifact = (path.parent / attempt["video"]).resolve()
                        if artifact.is_relative_to(path.parent.resolve()):
                            evidence.append(index.reference(artifact))
                case = pending_case(spec["game"], title, "repeated_runtime_oracle", label, evidence,
                    version=spec["version"], build_sha256=spec.get("build_sha256"), source_commit=spec.get("source_commit"),
                    environment=report.get("environment"), category=category, seed=spec.get("seed"), persona=spec.get("persona"),
                    repetition_count=len(checks), passing_repetitions=passed, expected=checks[0]["expected"],
                    actual=[c["actual"] for c in checks], synthetic="detector benchmark" in spec["game"].casefold(),
                    additional_equivalent_reports=[],
                    review_questions=["Is the asserted requirement valid for this game/build?", "Do screenshot/video and logs support the label?",
                                      "Is the result caused by the harness or network policy?", "Are the content and training rights approved?"])
                seen[signature] = case; cases.append(case)
    return cases, excluded


def historical_cases(root: Path, index: EvidenceIndex):
    path = root / "knowledge/private/historical-candidates.jsonl"
    cases = []
    text = index.read_text(path)
    if text is not None:
        reference = index.reference(path)
        for line_number, line in enumerate(text.splitlines(), 1):
            claim = json.loads(line)
            cases.append(pending_case(game_name(claim.get("game_root", "")), claim["text"].splitlines()[0][:180],
                "unverified_historical_assistant_claim", "unclassified", [{**reference, "line": line_number}],
                claim_id=claim["id"], excerpt=claim["text"][:1200], original_source=claim.get("source"), original_line=claim.get("line"),
                review_questions=["Locate the original build and actual test evidence.", "Separate claims about a fix from demonstrated before/after results.",
                                  "Reject irrelevant, unsupported or sensitive material."]))
    sources = root / "knowledge/private/verified-source-extracts"
    blood = sources / "blood-crown-035-summary.json"
    text = index.read_text(blood)
    if text is not None:
        report = json.loads(text)
        for text in report.get("resolvedFailures", []):
            cases.append(pending_case("Blood & Crown Chess", text, "source_attested_historical_summary", "reported_fix_candidate",
                [index.reference(blood)], before_version=report.get("baseVersion"), after_version=report.get("version"),
                after_assembly_sha256=report.get("finalNativeAssembly"), before_runtime_verified=False,
                after_runtime_verified=False, review_questions=["Locate the failing baseline recording/log and matching successful patched run.",
                    "Match both results to the same scenario, input and build/assembly hashes.", "This summary alone does not establish a verified fix pair."]))
    tuk = sources / "tuktuk-stock-reference.json"
    text = index.read_text(tuk)
    if text is not None:
        report = json.loads(text)
        reference = report.get("reference_regression", {})
        for text in reference.get("known_failures", []):
            cases.append(pending_case("Crazy TukTuk", text, "source_attested_historical_summary", "historical_defect_candidate",
                [index.reference(tuk)], reported_reproduced_in_stock=text in reference.get("reproduced_in_preserved_stock", []),
                stock_assembly_sha256=reference.get("stock_assembly_sha256"),
                review_questions=["Read the underlying reference case log and native recording.", "Confirm the intended collision/distribution requirement.",
                                  "Reproduce on the preserved build before labelling a new runtime verification."]))
    return cases


def build_review_pack(root: Path, output: Path, read_timeout=10):
    root = root.resolve()
    output.mkdir(parents=True, exist_ok=False)
    index = EvidenceIndex(timeout_seconds=read_timeout)
    runtime, excluded = runtime_cases(root, index)
    cases = runtime + historical_cases(root, index)
    queue = output / "review-queue.jsonl"
    queue.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases))
    counts = Counter(c["source_kind"] for c in cases)
    labels = Counter(c["proposed_label"] for c in cases)
    summary = {"created": now(), "cases": len(cases), "by_source": dict(counts), "proposed_labels": dict(labels),
        "human_reviewed": 0, "training_approved": 0, "split_assigned": 0,
        "unique_runtime_scenario_families": len({c["family_id"] for c in runtime}),
        "note": "Multiple builds and repeated runs are review evidence, not independent approved training examples.",
        "readable_evidence_files": sum(r["status"] == "bytes_hashed" for r in index.cache.values()),
        "unavailable_evidence_files": sum(r["status"] != "bytes_hashed" for r in index.cache.values()),
        "excluded_runs": excluded, "queue_sha256": hashlib.sha256(queue.read_bytes()).hexdigest(),
        "policy": "Proposed labels are review aids. No historical claim, fix, human judgement or training right is approved by generating this pack."}
    (output / "summary.json").write_text(json.dumps(summary, indent=2))
    lines = ["# GameLab dataset review queue", "", f"Prepared {len(cases)} cases; zero automatically approved for training.", "",
             "Review the requirement, evidence, build identity, label and content rights for each case. Keep inconclusive cases out of training.", "",
             "| Case | Game | Proposed label | Source |", "|---|---|---|---|"]
    for case in cases:
        title = case["title"].replace("|", " ").replace("\n", " ")
        lines.append(f"| {case['id']} · {title[:120]} | {case['game']} | {case['proposed_label']} | {case['source_kind']} |")
    (output / "REVIEW.md").write_text("\n".join(lines) + "\n")
    return summary
