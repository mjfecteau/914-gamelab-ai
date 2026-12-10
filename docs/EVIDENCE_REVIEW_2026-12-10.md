# GameLab-1 evidence review — December 10, 2026

Developed by [914 Labs](https://914labs.dev/).

A fresh private review pack contains seven proposed cases: **three synthetic Delivery lab control cases**, two reported Blood & Crown fixes and two historical Crazy TukTuk defect candidates. The synthetic controls are harness evidence, not actual gameplay acceptance for the four target games. These are **not seven verified game bugs or approved training examples**. The runtime evidence inventory has two fully hashed files and nine unavailable references; sixteen runs were excluded. Historical summaries do not substitute for matching failure/fix logs, build identities and recordings. Source data, private paths and recordings are excluded from this public repository.

The queue was sealed before tuning. Issue families, shared artifact hashes and shared source paths are joined transitively, so related versions, before/after evidence and repeated runs cannot cross splits. Seven cases form three independent groups: three reserved for future training, two for validation and two for tests. These are reservations only. **Zero human-reviewed cases, zero newly approved training cases and zero newly confirmed game fix pairs** resulted from this run. The review queue hash is `6368aa7021c4806719e671956901cd4dc86d9fe09d5d99c8fd4648a78c5ac855`. The seal verifier passed.

One additional supporting software QA case preserves an actual TLS certificate-verification failure and the successful synthesized-speech provider result after the fix. It is labelled as Otto software QA, separately from gameplay. It has not been approved for training and does not establish a physical microphone result.

File-provider evidence reads can stall even when the OS does not mark a file dataless. Hashing and text intake now use bounded independent readers. Unavailable or timed-out files never receive verified checksums. Originals and prior reviews are preserved. No large models or recordings were downloaded, no MSI job was preempted and no new training was performed.

## Reproduce the preparation

Use a new private output directory; existing review packs and seals cannot be overwritten.

```sh
python scripts/prepare_dataset_review.py --root /path/to/private/workspace --output /path/to/new/review --read-timeout 10
python scripts/seal_review_pack.py --queue /path/to/new/review/review-queue.jsonl --output /path/to/new/seal
python scripts/seal_review_pack.py --verify --output /path/to/new/seal
```

The sealed manifest contains case IDs and split assignments, while the private case file retains pending evidence for review. A JSON decision template accompanies the actual private pack. Sealing never changes labels, rights or training eligibility. Do not feed held-out cases into fine-tuning, retrieval examples, prompt development or repeated model selection.

## Remaining gameplay evidence

Bangui Biker, Blood & Crown Chess, Crazy TukTuk and Centrafrique: Seven Regions remain the benchmark targets. Recover readable original bug/fix logs and recordings; match input scenarios and build hashes; review healthy controls and false positives as well as defects. Get actual human label and rights review. Then run the unchanged primary model and any trained adapter against held-out cases using the same scoring protocol. Accuracy, false-positive rates, gameplay performance and model improvement are **not measured by preparing this pack**. Existing deterministic regression tests remain the first choice where they reliably answer the question.

Validation: **75 platform tests passed**, including transitive split isolation, tamper detection, duplicate rejection, order independence, preservation of existing seals and interrupted evidence reads. This is platform validation, not a model-quality benchmark.
