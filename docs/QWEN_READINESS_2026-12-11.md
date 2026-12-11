# Primary Qwen readiness and private review worksheet — 11 December 2026

The exact NVIDIA checkpoint and Linux ARM64 container metadata are pinned. The
primary model has **not started or evaluated any cases**. No tuning ran. The
[aggregate receipt](receipts/qwen-readiness-20261211.json) distinguishes upstream
metadata, staged partial files, runtime tests and human review.

## Checkpoint and container

The [official model repository](https://huggingface.co/nvidia/Qwen3.8-27B-NVFP4)
is public and lists Apache-2.0. Revision
`482ca0f3832238542f8f5295dde86b5f22711d80` has three weight shards and the
conditional-generation architecture `Qwen3_5ForConditionalGeneration`, including
vision configuration and image/video processor assets. Sixteen selected assets
total **21,944,962,547 bytes**. Code checks both the receipt hashes and the pinned
upstream LFS SHA-256 or Git-blob SHA-1 fingerprints; a self-written receipt alone
cannot qualify a different checkpoint. A future revision needs its own reviewed
fingerprints. These inference weights are not an assumed trainable SFT base.

The [NVIDIA single-Spark recipe](https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/models/qwen/qwen3.8-27b/dgx-spark/linux/vllm/128gb/nvfp4/recipe.yaml)
uses `nvcr.io/nvidia/vllm:26.10.pre1-py3`. The registry's index, Linux ARM64 child
manifest and image configuration were fetched and content-hashed. The pinned
ARM64 image is:

```
nvcr.io/nvidia/vllm@sha256:d661e4dc3972b9a3529f195fc404831e9e140863875b57a4e9013fac575f2ec9
```

Its 45 layers total 11,228,719,186 compressed bytes. Layers were **not pulled**;
manifest compatibility does not establish an installed or working runtime.
The proposed 8K context, two concurrent sequences and omission of optional
DFlash differ from NVIDIA's reference configuration. They remain unqualified.
The relevant SM12x kernel settings and 0.60 GPU-memory budget are retained;
vision is not disabled.

## Actual MSI observations and interruption

MSI reports Linux aarch64, NVIDIA GB10 compute capability 12.1 and driver
580.178.04. Before staging, available system memory was approximately 11 GiB
amid existing work at 96% aggregate GPU utilization. Docker access was denied;
noninteractive sudo also required a password. No account/group/socket change or
service eviction was attempted.

A single low-priority, resumable downloader verified the thirteen smaller
assets and began the first shard. Connections failed, and later live checks
showed host restarts. The first process was confirmed stopped before a detached
continuation reused the actual partial file. That continuation also stopped
across a subsequent restart. The last checked first-shard partial was
**2,218,786,816 bytes**, not a verified checkpoint. No completion receipt exists.
The reason for the host restarts is unverified. No additional downloader was
started after this repeated interruption; existing partials and logs remain.
A post-restart snapshot had about 32.5 GiB available memory and still denied
Docker access. Shared-host readings are not incremental model-memory results.

`python scripts/start_msi_vllm.py --output NEW-RECEIPT.json` is read-only by
default. It refuses launch without Linux ARM64/GB10, adequate current headroom,
container access, the installed pinned ARM64 image and fully reverified weights.
The **85 GiB available-memory threshold is a conservative local policy**, not a
vendor minimum or measured model requirement. `--execute` is explicit, rechecks
volatile capacity and publishes only loopback. It never pulls an image, prompts
for a password or stops other workloads. An operator must arrange a stable
capacity window and authorized container access before installation and startup.
Then run text, image and sampled-video smoke tests before the sealed baseline.

## Offline owner review

`scripts/build_owner_review.py` builds a private Bootstrap 5.3.9 worksheet from
case JSONL, an independently checked local Bootstrap stylesheet and optional
hashed media. It copies checked JSON/log evidence for direct local review,
without changing the sealed records. Stable CSS is pinned to the SRI published
in the [Bootstrap documentation](https://getbootstrap.com/docs/5.3/getting-started/introduction/).
There are no CDN requests or application accounts in this local worksheet.

The private packet contains **25 comparison cases, 44 evidence reports, two
standalone screenshots and two paired recording files**. A sandboxed local
Chrome check passed at 1440px and 390px, including filtering, no horizontal
overflow or external requests, and zero page errors. A synthetic fixture
verified the export guards and valid JSON download; no real owner decision was
entered. Decisions live only in the open tab until exported. The exported
self-attestation is a review worksheet, not authenticated approval or permission
to train. All real labels/rights remain pending and training eligibility false.

The two TukTuk stills were inspected: one shows a markedly tilted vehicle and
the other an upright pose. A still does not establish timing, contact, motion or
recovery success. They belong to an existing held-out evidence family and add
no independent training examples. Both Blood & Crown recording files match their source hashes. The video-viewing
capability became available later in the session: 14 visual frames per clip
were inspected across the full duration and the 4.75–6.75s fall window. Audio
tracks exist but were not requested or heard. This was sampled inspection,
not uninterrupted playback or NVIDIA Qwen inference.

Both clips show the capture and falling rider; camera framing and event timing
differ. At 5.25s the after rider is farther from the saddle, so equal timestamps
do not represent the same animation phase. The legacy near-zero after-event
target is inconsistent with the sampled opening board overview as a matched
fall phase. It remains flagged for recomputation against explicit event markers;
original timing data was preserved. Intended camera requirements and before/
after build provenance still need review. This is separate footage from the
modal-input controlled-reversion benchmark and supplies no confirmed-fix label.

All 25 cases remain test-only. Fine-tuning needs separate reviewed supervision,
confirmed source rights and a demonstrated advantage over deterministic checks.
This work creates neither a GameLab-1 adapter nor a custom checkpoint.

Validation: all 104 platform tests passed locally. The worksheet browser checks
used synthetic export decisions only; no real case was approved.
