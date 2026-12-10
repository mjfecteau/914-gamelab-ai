# GameLab-1 evidence review — December 10, 2026

Developed by [914 Labs](https://914labs.dev/).

The final private v2 review queue contains **12 pending cases**: three synthetic Delivery lab controls, four unverified Blood & Crown/Crazy TukTuk history candidates, four observations from an existing Centrafrique: Seven Regions run and one unsupported QA-harness claim. These are not twelve verified game bugs or approved training examples. A separate Otto TLS software fix pair preserves actual before/after runtime receipts; it is excluded from gameplay counts.

## Actual game evidence recovered

The existing MSI Centrafrique run recorded two attempts on version `0.9.1 MSI source snapshot`, build hash `44533c18a92b0ab2188a406b2b50758b1b77130096150ce46763862d37bc1a54`. Only the 83,844-byte report and two screenshots were retrieved for review. Their bytes were hashed; both screenshots were visually inspected. They show the territory map and reinforcement phase. Both attempts recorded HTTP 200 and no uncaught JavaScript errors. No game was rerun and no model was loaded for this review. Original recordings and active MSI jobs were preserved.

The review caught an overclaim: the oracle named **New game can be opened through menu** only checked for `Reinforce` text. Both input logs show quick-play and keyboard inputs, with no menu action. Its configuration label now says **Reinforcement phase appears after quick play**. The actual menu workflow remains untested. This is a QA-harness correction, not a confirmed game defect or a measured model false-positive rate.

Four other game-history cases still depend on historical summaries and matching original failure/fix evidence. Sixteen unavailable or incomplete runs were excluded from the initial intake; nine references remain unavailable. A summary, inaccessible artifact or repeated run is not an independent confirmed fix.

## Held-out reservation

Issue families, shared artifact hashes and source paths are joined transitively before reserving splits. The twelve cases form **four independent groups**: eight reserved for future training, two for validation and two for tests. These are reservations only: zero human-reviewed cases, zero newly approved training cases and zero newly confirmed game fix pairs. No model was trained or scored.

Queue SHA-256: `814684a4f8d1717caece5d0d058babe036ae998d41b07766648f8f4cb5b57047`.

Assignment-bound seal SHA-256: `aaaf3505bddd25896302868503271b9acf9c7682a2036d3cb4ab5bd2ee50f84c`.

The verifier passed with the external seal above. The earlier v1 pack remains preserved; neither version has been used for training, retrieval, prompt development or model selection. Source data, private paths and recordings remain excluded from this public repository.

```sh
python scripts/prepare_dataset_review.py --root /path/to/private/workspace --output /path/to/new/review --read-timeout 10
python scripts/seal_review_pack.py --queue /path/to/new/review/review-queue.jsonl --output /path/to/new/seal
python scripts/seal_review_pack.py --verify --output /path/to/new/seal --expected-seal YOUR_RECORDED_SEAL_HASH
```

Use a fresh output directory. Existing packs cannot be overwritten. Text intake and hashing use bounded independent readers because file-provider reads can stall even without the OS dataless flag. Interrupted files never receive verified checksums. A private JSON decision template accompanies the v2 pack; producing it does not approve labels or commercial rights.

## Remaining qualification

Bangui Biker, Blood & Crown Chess, Crazy TukTuk and Centrafrique: Seven Regions remain the benchmark targets. Recover readable original bug/fix logs and recordings, match scenarios/build hashes, and review healthy controls and false positives as well as defects. Get actual human label and rights review. Then compare the unchanged primary model and any trained adapter on held-out cases under the same scoring protocol. Accuracy, false-positive rates, gameplay performance and model improvement remain unmeasured by this preparation. Deterministic testing remains the first choice when it reliably answers the question.

Validation: **76 platform tests passed**, including transitive split isolation, external seal verification, assignment/case tampering, duplicate rejection, order independence, preservation of earlier packs and interrupted evidence reads. This is platform validation, not a model benchmark.
