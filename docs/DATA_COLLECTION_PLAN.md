# Building the GameLab-1 dataset

The next milestone is a trustworthy evaluation set and reviewed gameplay evidence. The existing 15 rows are small structured test facts. They are useful for validating the pipeline, but do not establish enough diversity or quality to justify fine-tuning Qwen.

## Starting material

- 330 game-project Codex sessions were inspected, producing 95 quarantined assistant claims. These are leads to original logs, recordings, commits and fixes, not ground-truth labels.
- Existing GameLab runs contain real screenshots, video, controls, environments and repeated assertions. The review pack groups these by scenario and build, rather than treating every frame as an independent example.
- The retained Blood & Crown 0.3.5 summary describes two corrected failure scenarios. Both need their underlying failing and passing evidence matched before becoming verified fix pairs.
- Crazy TukTuk's retained stock reference report describes two reproduced failures. Its underlying native logs and clips still need review. The source report alone is historical evidence, not a fresh GameLab reproduction.

Run `python scripts/prepare_dataset_review.py` to create a new private review pack. Each pack has `REVIEW.md`, `review-queue.jsonl` and a summary. Evidence files stay in their existing locations and are hash-referenced. Existing review packs cannot be overwritten. Generated candidates have no approved training rights, no confirmed label and no assigned split.

## Collection targets

| Game | Prioritize actual scenarios | Evidence and oracle |
|---|---|---|
| Bangui Biker | Successful/missed deliveries, timer changes, scores, damage, collisions, pause/resume, language and touch input | Input recording, before/after state, screenshots/video and explicit score/timer/delivery invariants |
| Blood & Crown Chess | Legal/illegal moves, checkmate, capture/undo/reset, modal input ownership, knight/horse motion | Chess-rule oracle for rules; matching build hashes and clips for captures/motion; human review for visual quality |
| Centrafrique | Territory selection, reinforcement/combat/turn phases, AI completion, save/load, mobile map controls | Deterministic rules/state tests plus actual UI recordings; identical seeds and scenario versions |
| Crazy TukTuk | Boarding, passenger movement, duplicate fares, pickup/drop-off, recovery, roof/terrain collisions and NPC distribution | Native-worker adapter or retained native footage with actual controller/physics logs; no browser-only substitution |

Collect different seeds, difficulty settings, orientations and personas when they exercise different behavior. Repeated frames or unchanged runs are corroborating evidence, not automatically new independent examples. Track unavailable adapters and inaccessible originals explicitly.

## Review and labels

For each case, establish the game/build, intended requirement, actual outcome, relevant frame or video time range, input sequence, logs, reproduction frequency and rights. Label one of:

- **Confirmed defect:** a valid game requirement fails reproducibly and the evidence supports that specific failure.
- **Healthy control:** the matched behavior meets the requirement. Include visually unusual but valid behavior so the model learns to avoid false alarms.
- **Verified fix pair:** the same scenario fails before a specific patch and passes afterward, with both build identities and evidence retained.
- **False positive:** an earlier detection is disproven by evidence; retain the correction and why the original inference failed.
- **Inconclusive:** insufficient evidence, an uncertain requirement, unavailable build, or harness failure. Exclude this from supervised ground truth.

Automated deterministic oracles can review rules, numeric invariants and repeated failures. Record that the review was automated. A person should review subjective animation/UI judgments and ambiguous game requirements. Never invent the root cause; an unknown cause is an acceptable label field.

For a fix pair, check matching scenario, controls and environment, a failing baseline, the patch/commit, a passing patched build and neighboring regression tests. A successful later run alone does not prove a fix. Do not modify an original game or introduce a defect into its authoritative checkout; controlled variants belong in isolated benchmark fixtures or checkouts.

Approve content/training rights separately from correctness. Keep private projects and recordings private. Exclude unrelated personal/military/legal data, secrets and restricted third-party model outputs. Synthetic seeded defects remain explicitly synthetic and supplement real game cases.

## Freeze evaluation before model development

Use a modest first review milestone, such as 100 independent benchmark cases with both defects and healthy controls across supported systems. This is a planning target, not a guarantee of statistically reliable performance or sufficient training data. Expand underrepresented classes and assess uncertainty using the actual sample counts.

Keep entire related episodes, near-duplicate frames and bug/fix families together. Prefer additional evaluations on unseen builds and a held-out game. Freeze IDs, labels, source hashes and a dataset revision before tuning. Held-out answers, evidence summaries and confirmed-fix explanations must be excluded from training, prompt examples and retrieval context during evaluation.

Run the same held-out scenarios against deterministic QA and the unchanged Qwen base. Record detection precision/recall, false positives on healthy cases, critical misses, response validity, gameplay completion where supported, latency and actual memory use. The two-image Mistral experiment is not a Qwen baseline or a sufficient benchmark.

Create training examples from the separate approved pool: a bounded screenshot/clip or structured state and objective, followed by the reviewed answer/action/reproduction steps. Grow this pool in response to measured failure patterns and learning curves. The current script's 100-record check is only an engineering guardrail; passing it does not demonstrate training readiness.

Fine-tune only when there is a plausible benefit over the base model and deterministic method. Evaluate the resulting adapter against the frozen set and retain it only if the improvement is useful without unacceptable false positives, missed severe defects or resource costs. No training benefit has yet been measured.
