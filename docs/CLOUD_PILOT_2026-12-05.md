# GameLab-1 A100 experimental pilot

Developed by [914 Labs](https://914labs.dev/).

The user approved transferring 409 sanitized editorial QA examples and the
runner to their existing Vast.ai A100 instance **64295326**. The RTX PRO 6000
instance **64300017 belongs to Muse and is excluded**. No rental or billing
settings were changed. The primary MSI NVFP4 serving configuration is unchanged.

## Scope and evidence

This is a text QA instruction experiment, not gameplay training or visual bug
classification. Its source targets are policy-assisted editorial guidance from
historical requests, not independently verified bugs and confirmed fixes. Raw
chat archives, source paths, original screenshots, credentials and operational
intelligence were excluded from the payload. The private payload is not published.

The split contains **296 training, 13 validation and 100 held-out test** examples.
Entire projects are disjoint between splits. Fax Me Maybe, Kingswood Chess and
Moodbucks are held out for testing. A generation prompt contains the source
request and output contract; it excludes the reference answer.

The test split contains 9 Fax Me Maybe, 85 Kingswood Chess and 6 Moodbucks
examples. Its provisional reference labels are 90 requests and 10 unverified
malfunction reports. It is neither project-balanced nor a verified defect set.

## Reproducible configuration

- Base: `Qwen/Qwen3.8-27B`, Apache-2.0, revision
  `37561816e66b5b9153b1b64c10968c18c1e6f4a0`.
- Unquantized BF16 training base; this is separate from NVIDIA's NVFP4 inference
  checkpoint. No multimodal tuning is attempted.
- A100 80GB PCIe, x86_64, compute capability 8.0, driver 595.91.07.
- Existing NVIDIA CUDA 13.4 / PyTorch 2.14.0a0 container; isolated venv pins are
  in `training/requirements-a100-pilot.txt`. The container image digest was not
  independently verified; these pins do not recreate the entire base image.
- CUDA BF16 matmul, model-family support and `pip check` passed on this host.
- Optional Hub kernels are disabled (`USE_HUB_KERNELS=NO`, `use_kernels=False`)
  so the offline job uses installed PyTorch implementations, including reference
  implementations for unavailable recurrent-attention kernels.
- One fixed, at most two-hour workflow including preparation. The limit bounds
  the job, not the lifetime or account charges of already-rented instances.

## Evaluation and training decision

The baseline first scores validation assistant-token loss and generates validation
responses. A validation-only retry at a larger generation cap is allowed if the
first cap truncates answers. The final cap is shared by baseline and post-tuning
test evaluation. The held-out test cannot select hyperparameters or decide whether
training should run.

The narrow automatic rubric checks required JSON fields/types, at least two
proposed checks, and the exact completion value `not_established`. It does not
grade whether every requested behavior or numeric constraint was preserved.
Evidence-status agreement with the provisional editorial target is diagnostic.
Perfect validation reporting under this narrow rubric skips unnecessary tuning;
it does not qualify the model as an accurate game QA system.

If validation fails that rubric and supervision passes review, the pilot allows one epoch of language-only
LoRA: rank 8, alpha 16, dropout 0.05, learning rate 0.00002, batch size 1,
gradient accumulation 8, seed 914, context limit 2048. Prompt tokens are masked
from loss, full assistant responses and EOS are supervised, and oversized examples
are rejected rather than silently truncated. Vision parameters remain frozen.
There are 296 examples and 37 planned optimizer steps, conditional on successful
execution. Planned steps are not training results.

## Measured results

The baseline completed successfully on 5 December UTC (6 December in Bangui).
**No fine-tuning ran: zero optimizer steps and no adapter.** The validation-only
rule selected no training because the base passed the narrow reporting rubric.
This result does not establish that semantic QA needs no improvement.

| Measurement | Validation | Held-out test |
| --- | ---: | ---: |
| Cases | 13 | 100 |
| Required fields/types and check count | 13/13 | 100/100 |
| Completion value `not_established` | 13/13 | 100/100 |
| Agreement with provisional evidence labels | 13/13 | 91/100 |
| Capped generations | 0 | 0 |
| Generation wall seconds | 100.60 | 709.72 |
| Amortized seconds per case, batch size 2* | 7.74 | 7.10 |
| Peak PyTorch allocated GPU GiB | 51.52 | 51.61 |
| Peak PyTorch reserved GPU GiB | 53.33 | 53.34 |

*The final validation batch has one case. Amortized throughput is not isolated
single-request latency. Python and prompt-processing overhead are included.

The corrected model/evaluation process took 838.74 seconds, excluding checkpoint
download and earlier failed preparation attempts. Peak process RSS was 52.34 GiB.
Validation assistant-token NLL was 1.767525 on 1,278 target tokens. It is not defect
accuracy. The resource observer measured about 53.84 GiB GPU use during inference.
After process exit, `nvidia-smi` reported zero compute applications and 0 MiB
used. The existing A100 rental remains active; no stop or billing change was made.

The pinned public base downloaded successfully (55,563,006,776 weight bytes,
714.24 seconds). Seven uploaded code/data files were hash-verified. An incompatible
Hub pin was rejected before execution; upgrading the isolated Datasets package
resolved it and yielded a clean dependency check. The next model-load attempt
failed when default optional kernels requested an uncached online dependency.
Its failure receipt is retained and records zero optimizer steps. The corrected
offline load then succeeded. Existing game-QA environments and caches were retained.

## Interpretation and review queue

All 13 validation reference labels are `user_request_only`; the validation split
provides no malfunction-labelled examples for testing evidence classification.
The test labels are also provisional. Nine disagreements comprise eight cases
where the reference says request and the model says unverified report, and one
case in the opposite direction. These counts are **not measured defect false
positives or recall**. Several reference labels appear questionable: blurry
pieces, stretched knights and wrong-version screenshots describe observed issues
but were assigned request labels. No game build was tested to adjudicate them.

A Codex agent review of all 13 validation outputs also found semantic overreach
in the PaceTally rebrand brief: proposed checks add renaming all bundle identifiers,
which the source did not request, and cover only part of its multi-item request.
The private review files record one validation candidate and nine held-out label
candidates. They need human adjudication. Test cases remain held out and were not
added to training. No reference label was silently corrected after evaluation.

After these findings, the local runner gained an additional training gate:
supervision must have human adjudication and confirmed commercial training rights,
bound to the exact training-split SHA-256. Upload approval does not satisfy that
gate. The new guard passed unit tests; it was added after the cloud baseline and
is not represented as an A100 training result. The frozen source that actually
ran is retained in the result bundle. The original approved export is unchanged.

Runtime defect accuracy, false-positive rate, gameplay performance, visual QA
accuracy and MSI model resource consumption remain unmeasured by this text
experiment. No training loss, trained adapter or post-tuning improvement exists.
The LoRA execution path has not been exercised on GPU. No experimental model was
added to production serving.

## Evidence and verification

The sanitized metrics receipt is [cloud-qwen27b-pilot.json](receipts/cloud-qwen27b-pilot.json).
The model registry records the base separately from the GameLab-1 initiative and
MSI NVFP4 model. Base license: [pinned Apache-2.0 file](https://huggingface.co/Qwen/Qwen3.8-27B/blob/37561816e66b5b9153b1b64c10968c18c1e6f4a0/LICENSE).

Private detailed responses, failed-attempt logs, executed source and resource
snapshots are stored under `outputs/cloud-training/20261205-a100/result/` locally.
The collected bundle SHA-256 is `e86a17923ab2bdc36ec39798c51c9df74b3c616c71caf09d65581ddf22c7c45e`; all 32 indexed files were verified after
transfer, with a separate collection manifest as the 33rd bundled file.
A local audit checked held-out IDs, recomputed the recorded grades, and confirmed
strict four-field/nonempty/enum conformance on all 113 generated responses.
Five targeted unit tests pass; the updated runner compiles. These checks establish
execution and reporting integrity, not the unmeasured QA capabilities above.
