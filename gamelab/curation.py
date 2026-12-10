"""Game-only intake. Historical prose is quarantined until evidence review."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .domain import digest, now

GAME_TERMS = re.compile(r"bangui.?biker|blood.?and.?crown|blood.?crown|centrafrique|crazy.?toktok|crazy.?tuktuk", re.I)
EXCLUDED = {".git", "node_modules", "Library", "Temp", "venv", ".venv", "Packages", "__pycache__", "_Recovery"}


def redact(text):
    text = re.sub(r"(?i)(bearer\s+)[\w.\-]{16,}", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)((?:api[_-]?key|token|password|secret)\s*[=:]\s*)[^\s,;\"']+", r"\1[REDACTED]", text)
    text = re.sub(r"(?:gh[pousr]_[A-Za-z0-9_]{20,}|hf_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{16,})", "[REDACTED]", text)
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[EMAIL]", text)
    text = re.sub(r"(?<!\w)(?:\+\d{1,3}[ -]?)?(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}(?!\d)", "[PHONE]", text)
    text = re.sub(r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)", "[IP]", text)
    return text


def local_bytes(path):
    try:
        stat = path.stat()
        return not (getattr(stat, "st_flags", 0) & 0x40000000) and not path.is_symlink()
    except OSError:
        return False


def catalog_sources(roots: list[Path], output: Path, max_files=5000):
    import os
    entries, skipped = [], []
    for root in roots:
        if not root.exists():
            skipped.append({"path": str(root), "reason": "inaccessible"}); continue
        for directory, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if d not in EXCLUDED and not d.startswith(".")]
            for filename in files:
                p = Path(directory) / filename
                if len(entries) >= max_files:
                    break
                if p.suffix.lower() not in {".md", ".json", ".jsonl", ".log", ".png", ".jpg", ".webm", ".mp4", ".py", ".js", ".cjs", ".mjs", ".cs", ".ts"}:
                    continue
                if not local_bytes(p):
                    skipped.append({"path": str(p), "reason": "cloud_placeholder_or_symlink"}); continue
                size = p.stat().st_size
                # Large video originals stay in place; metadata is not a verified copy or usable training example.
                checksum = None
                if size < 4 * 1024 * 1024:
                    checksum = hashlib.sha256(p.read_bytes()).hexdigest()
                entries.append({"source": str(p), "bytes": size, "sha256": checksum,
                                "state": "quarantined", "training_eligible": False, "rights": "needs_review"})
            if len(entries) >= max_files:
                break
    output.parent.mkdir(parents=True, exist_ok=True)
    value = {"created": now(), "entries": entries, "skipped": skipped, "limit": max_files,
             "policy": "References only; no source originals changed, no training or correctness inferred"}
    output.write_text(json.dumps(value, indent=2))
    return value


def ingest_sessions(session_root: Path, game_roots: list[Path], output: Path, max_sessions=100):
    """Read only sessions whose recorded working directory belongs to a game root.

    Store bounded relevant final answers as candidates; never bulk-copy unrelated chat contents.
    """
    roots = [str(p.resolve()) for p in game_roots]
    records, inaccessible, sessions = [], [], 0
    for p in sorted(session_root.rglob("*.jsonl"), reverse=True):
        if sessions >= max_sessions:
            break
        if not local_bytes(p):
            inaccessible.append(str(p)); continue
        try:
            with p.open() as f:
                first = json.loads(f.readline())
                cwd = first.get("payload", {}).get("cwd", "")
                if not any(cwd == r or cwd.startswith(r + "/") for r in roots):
                    continue
                sessions += 1
                for number, line in enumerate(f, 2):
                    if len(line) > 2_000_000:
                        continue
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    payload = item.get("payload", {})
                    text = ""
                    if item.get("type") == "event_msg" and payload.get("type") == "agent_message" and payload.get("phase") in {"final_answer", "final"}:
                        text = payload.get("message", "")
                    elif item.get("type") == "response_item" and payload.get("type") == "message" and payload.get("role") == "assistant" and payload.get("phase") in {"final_answer", "final"}:
                        text = "\n".join(c.get("text", "") for c in payload.get("content", []) if isinstance(c, dict))
                    if text and GAME_TERMS.search(text) and not any(x in text.lower() for x in ['"risk_level"', '"user_authorization"', 'force commander', 'military intelligence']) and re.search(r"test|bug|fix|regression|failed|passed|score|collision|crash|timer|interface", text, re.I):
                        text = redact(text[:12000])
                        records.append({"id": digest(text), "text": text, "source": str(p), "line": number,
                                        "source_kind": "historical_assistant_claim", "state": "quarantined",
                                        "training_eligible": False, "rights": "needs_review", "game_root": cwd})
        except (OSError, ValueError) as error:
            inaccessible.append(str(p) + ":" + type(error).__name__)
    unique = {r["id"]: r for r in records}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in unique.values()))
    receipt = {"created": now(), "sessions_read": sessions, "candidate_records": len(unique), "inaccessible": inaccessible,
               "policy": "Game-specific final answers only; historical claims remain unverified until source-evidence review. No unrelated legal/military/personal sessions imported."}
    output.with_suffix(".receipt.json").write_text(json.dumps(receipt, indent=2))
    return receipt


def curate_dataset(records: list[dict], output: Path):
    """Create leakage-resistant game-level splits from explicitly reviewed records."""
    accepted, rejected = [], []
    for row in records:
        eligible = (row.get("state") in {"verified", "fixed", "false_positive"} and row.get("training_eligible") is True
                    and row.get("rights") == "commercial_approved" and row.get("reviewed_by")
                    and row.get("evidence") and row.get("game") and row.get("messages"))
        if eligible:
            accepted.append(row)
        else:
            rejected.append(row.get("id", "unknown"))
    seen, counts = set(), {"train": 0, "validation": 0, "test": 0}
    games = sorted({row['game'].casefold() for row in accepted}, key=digest)
    split_by_game = {}
    if len(games) >= 3:
        split_by_game = {game: ('test' if i == 0 else 'validation' if i == 1 else 'train') for i, game in enumerate(games)}
    output.mkdir(parents=True, exist_ok=True)
    files = {name: (output / (name + ".jsonl")).open("w") for name in counts}
    try:
        for row in accepted:
            key = digest(row["messages"])
            if key in seen:
                continue
            seen.add(key)
            group = digest(row["game"].casefold())
            bucket = int(group[:8], 16) % 10
            split = split_by_game.get(row['game'].casefold(), "test" if bucket == 0 else "validation" if bucket == 1 else "train")
            record = {"messages": [{"role": m["role"], "content": redact(m["content"])} for m in row["messages"]],
                      "source_id": row["id"], "game": row["game"], "label": row["state"], "evidence": row["evidence"]}
            files[split].write(json.dumps(record) + "\n"); counts[split] += 1
    finally:
        for file in files.values():
            file.close()
    manifest = {"created": now(), "counts": counts, "rejected": rejected, "split_policy": "game-level hash split; no game appears in multiple splits",
                "training_ready": all(counts.values()), "deduplicated_examples": len(seen)}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest
