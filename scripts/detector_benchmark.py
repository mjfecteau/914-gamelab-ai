"""Known seeded defects plus healthy controls. Real browser runs, separate from game results."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamelab.domain import CampaignSpec
from gamelab.engine import run_campaign


def main():
    output = Path(sys.argv[1] if len(sys.argv) > 1 else "outputs/detector-benchmark")
    base = json.loads(Path("configs/seeded-healthy.json").read_text())
    cases = []
    for mode in ["none", "score", "timer", "crash"]:
        raw = {**base, "version": mode + "-v1", "url": "http://127.0.0.1:9151/?defect=" + mode}
        result = run_campaign(CampaignSpec.model_validate(raw), output / "runs", {"http://127.0.0.1:9151"}, trusted_first_party=True)
        confirmed = [f for f in result["findings"] if f["status"] == "confirmed"]
        expected = {"none": None, "score": "Collected parcel never reduces score", "timer": "Running timer counts down", "crash": "No uncaught JavaScript exceptions"}[mode]
        detected = expected is not None and any(f["title"] == expected for f in confirmed)
        cases.append({"mode": mode, "run": result["id"], "expected_defect": expected, "detected": detected,
                      "false_positives": len([f for f in confirmed if f["title"] != expected]), "status": result["status"]})
    positives = [c for c in cases if c["expected_defect"]]
    summary = {"suite": "seeded DOM/browser defect benchmark, not unseen game accuracy", "cases": cases,
               "known_defect_recall": sum(c["detected"] for c in positives)/len(positives),
               "healthy_case_false_positive_rate": float(cases[0]["false_positives"] > 0),
               "limitations": "Three deliberately simple known defects, one healthy control; no estimate of real-world model accuracy."}
    (output / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    if any(c["status"] != "completed" or c["false_positives"] for c in cases) or summary["known_defect_recall"] != 1:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
