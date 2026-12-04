from collections import defaultdict

CATEGORIES = ["stability", "performance", "playability", "user_interface", "visual_quality",
              "accessibility", "difficulty_balance", "control_responsiveness", "progression"]


def score_run(attempts: list[dict], findings: list[dict], required: list[str], threshold: int) -> dict:
    groups = defaultdict(list)
    for attempt in attempts:
        for check in attempt.get("checks", []):
            groups[check["category"]].append(check)
    scores = {}
    for category in CATEGORIES:
        checks = groups[category]
        scores[category] = {
            "score": round(100 * sum(c["passed"] for c in checks) / len(checks), 1) if checks else None,
            "status": "evaluated" if checks else "not_evaluated",
            "assertions": len(checks),
            "distinct_assertions": len({c["name"] for c in checks}),
            "confidence": "limited" if checks else "none",
            "evidence": sorted({c["evidence"] for c in checks}),
            "weight": 1,
        }
    missing = [c for c in required if c not in scores or scores[c]["score"] is None]
    critical = any(f["status"] == "confirmed" and f["severity"] in {"critical", "high"} for f in findings)
    evaluated = [x["score"] for x in scores.values() if x["score"] is not None]
    average = round(sum(evaluated) / len(evaluated), 1) if evaluated else None
    below = [c for c in required if c in scores and scores[c]["score"] is not None and scores[c]["score"] < threshold]
    gate = "insufficient_coverage" if missing else "blocked" if critical or below else "passed_configured_checks"
    return {"categories": scores, "evaluated_average": average, "release_readiness": {
        "status": gate, "score": None, "required_categories": required, "threshold": threshold,
        "missing": missing, "below_threshold": below, "blocking_defect": critical},
        "methodology": "Equal category weights; score is passed assertions / executed assertions. Narrow coverage is not whole-game quality or human enjoyment."}
