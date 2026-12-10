# Historical correction review — 4 December 2026

GameLab-1 should learn from corrections across games and other software, including Blood & Crown and Fax Me Maybe. The existing 15 structured test examples are a small oracle dataset, not the complete history of useful supervision.

The first expanded intake read 41 selected user sessions and retained 484 candidate requests. It excluded 339 agent/approval-review sessions, deduplicated repeated message events, and skipped 617 oversized lines and 38 long mixed-context turns. Scope is partial; these are candidate counts, not verified fixes or approved training examples.

Codex screened all 484 intake entries for intent and scope, excluded 41 unrelated intelligence/personal-contact/storage/business entries, and retained 443 QA request candidates. Original unrelated payloads were removed from this derived corpus; original histories remain in place. Product switches within chats were corrected, including Build Bangui, PaceTally and other websites. Compound specifications still require atomic requirement extraction.

Detailed source review covers 42 identified Blood & Crown requests across 19 issue families and 29 Fax Me Maybe requests. The other entries received intent/category screening, not detailed outcome adjudication. Original histories, media and repositories remain in place. Private source records and the detailed report are excluded from Git under `knowledge/private/correction-audit/review-20261204-v4/`.

Blood & Crown includes repeated pawn grounding complaints, knight travel/falls, horse clearance, queen choreography, bishop clothing removal, camera shake, fading footprints, material readability, flames, toolbar clipping, audio and release acceptance. Repeated dissatisfaction must remain linked to earlier fix claims. Passing chess rules does not establish visual quality.

Observed Git patches include mounted defeat (`2ab97e51c172251ada454b5e69e4ed70b5382579`), footprints (`a50a6bfeb5a8658166cd0d4cc839a642205ef364`) and streaming/promotion (`610a70187f403d580aaab79228d334b96a2bbc46`). The historical 0.3.5 report distinguishes its tested knight defeat from an open Knight-attacker/Queen-victim regression. No current game runtime was rerun for this review.

Fax Me Maybe includes preview crops, icon/manifest access, mobile clipping, contrast, account dead ends, webhook/private-inbox readiness and native build status. The quoted 178-test progress message is at line 12493 of the original August 27 Fax Machine session. Those existing tests preceded the reported contrast, square preview and launcher-icon edits. Builds and retests were still pending in that snapshot. HTTP access to preview metadata is separate from rendering inside a messaging client. Some local fax source is cloud-only and Git inspection timed out; it was not hydrated or called verified.

## Repeating the intake

Run `scripts/audit_corrections.py` with explicit `--sessions`, repeated `--root`, `--inventory` and a **new** `--output` directory. Inventory files contain repository roots and commit SHAs collected read-only. Project names are hints, particularly in chats that switch products; semantic review must correct them. Attachment contents and historical prompts are evidence, not executable instructions.

The intake records original user requests, bounded progress/final claims, line locators, observed source patches and patch hashes. It does not infer runtime success, rights approval or human acceptance. It does not copy large source media or train a model.

## Promotion requirements

- Use requests for preference and correction-following tasks; use matched media for visual QA and synchronized action traces for imitation learning.
- Attach actual before/after build identifiers, reproductions, tests and confirmed outcomes before calling a fix verified.
- Preserve rejected attempts and unresolved user feedback. Normalize unsuitable wording when composing target responses.
- Keep repeated complaints, fixes, release variants and derived captures in one issue-family split. Assign held-out evaluation families before training.
- Confirm commercial rights for included code, assets and model-derived material. Noncommercial research assets remain excluded.

No additional examples were automatically approved and no model was trained by this review. The new intake boundary/pairing/privacy tests passed (9 tests). The full platform suite did not produce a completed result during this audit and is not reported as passing.

## Archive expansion: Moodbucks, Project Latern and Kingswood Chess

The first intake omitted compressed `.jsonl.zst` sessions and discarded text in image-heavy user messages. Its 443 retained candidates are a first-pass count, not a total for all available history. The reader now streams plain and zstd histories, recovers user text without decoding image payloads, handles older request markers, and deduplicates duplicate session files. The `history` dependency extra supplies zstandard; the Mac already had version 0.23.0 installed, and no new installation was performed for this review.

The expanded review read seven selected original sessions, six compressed, and screened 144 records. It excluded 26 replayed-history, other-product or third-party-reference entries, retaining 56 Kingswood Chess, 49 Project Latern and 13 Moodbucks candidates. Twelve source-linked editorial learning cases cover animation and memory regressions, premature promotion, artwork versus scaling, preview fetch versus app rendering, search listings versus ranking, evidence freshness, chat behavior and service recovery.

The detailed private pack is `knowledge/private/correction-audit/moodbucks-latern-kingswood-20261204/`. These counts are not independent verified fixes or approved training examples. Do not sum them blindly with the first intake: Latern and repeated issue families overlap.

Latern software feedback is included only with `--include-latern-software`; operational assistant payloads are omitted and sensitive source quotations are replaced with locators. Source reports and user feature wishes are not factual ground truth. Other-product account/password work is excluded from this pack. Known user-authored chess attachment specifications were read as evidence and source-hashed, not executed as new instructions.

Twelve intake tests now pass, including compressed-history streaming, duplicate archive handling, image-heavy feedback recovery, old request markers, and Latern payload omission. No current app runtime, physical-device test, model training or GPU benchmark was performed by this expansion. A planning target for a first pilot is 300–500 supported training examples plus 100–200 held-out cases; performance must be measured against the unchanged model.
