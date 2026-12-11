# Native evidence review and model baseline — 11 December 2026

The existing Mistral 24B base model agreed with the machine oracle on **16 of
18 observations**, detecting **2 of 4 defect observations** and making **0 false
alarms on 14 healthy observations**. The explicit deterministic rules classified
all 18 correctly. These are small, correlated telemetry/input-state checks, not
human-labelled visual QA or general gameplay accuracy. No model was trained.

The [aggregate execution receipt](receipts/native-state-baseline-20261211.json)
records the measurements. Private prompts, answers, source copies, logs and
review queues remain on the owner's machines.

| Method | Correct observations | Detected defect observations | False alarms on healthy observations | Decision coverage |
|---|---:|---:|---:|---:|
| Existing Mistral Small 3.2 24B Q4_K_M | 16/18 | 2/4 | 0/14 | 18/18 |
| Explicit deterministic predicates | 18/18 | 4/4 | 0/14 | 18/18 |

The model's 88.9% agreement accompanies **50% defect recall**. Majority healthy
cases make the agreement figure alone misleading. Zero false positives on just
14 correlated healthy observations does not establish a general false-positive
rate. No abstentions or invalid final JSON responses occurred.

## Evidence review before inference

The [earlier pack](NATIVE_FIX_PAIRS_2026-12-10.md) has 15 comparison cases across
two evidence families. Its externally pinned seal remains unchanged:
`0ac5a64c4bfc77d76c9ea75b105b28432beb14cf15b6250d564e58e3295a21ed`.

Nine comparisons provide every input needed to judge their complete assertion.
Each contributes a before and after observation, with two recorded repetitions
inside each input: **18 inference requests, not 36 independent examples**.
The resulting gold has four defect and 14 healthy observations.

Six Crazy TukTuk comparisons were excluded before predictions:

| Native assertion | Missing evidence |
|---|---|
| Sidewalk upright driving | Grounded-wheel count |
| Wall boundary preservation | Position when checked; the serialized position is from the later reverse interval |
| Reverse exit | Final reverse speed; the trial field retained its default value |
| Hydraulic airborne stunt | The airborne boolean |
| Upright hydraulic landing | Grounded-wheel count |
| Continuous pedestrian collisions | Collision mode and layer-ignore state |

Inferring those missing conditions from a screenshot or a different field would
weaken the original requirement. The other TukTuk predicates cover final upright
tilt, horizontal motion/speed, sidewalk exit coordinate and steering heading
change. Blood & Crown uses the five recorded modal-button conditions from the
explicitly labelled controlled reversion; it is native component integration,
not a recovered historical failing release or a full UI workflow.

The preparer independently recomputes observable predicates and checks them
against the frozen native outcomes. Review records distinguish machine review
from human review. **Human-reviewed labels: zero. Training-approved cases: zero.**
Content/training-rights approval remains an owner-review task.

Requirements and measured inputs are in one file; gold, before/after identity,
source IDs and verdicts are in a separate file. The request builder uses an
allowlist and never sends native pass/fail lists or gold answers. All three
files and the system instruction are bound to an external bundle seal:
`3c6da8dd9bc090879f0785544b8c263657717ab31dec59ffc168b36927ca21bb`.

## Model execution and errors

The configured exact NVIDIA Qwen endpoint was unavailable and evaluated zero
cases. The compatibility run used the already loaded Mistral Small 3.2 24B
Q4_K_M model on MSI ARM64/GB10 through its existing local llama.cpp server.
It is not a Qwen result or a GameLab-1 adapter. Model requests used temperature
zero, seed 914 and a 256-token cap, serially. No model was downloaded or loaded.

The actual installed model file was checksum-verified:
`41a5b0c36a28a3a0480ce2e4007d3a21e3298be70e2b9a103960581412997dca`,
15,177,369,888 bytes. No LoRA arguments were present in the serving process.
The installed license blob was also hashed and identifies Apache-2.0, consistent
with the [upstream model card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506).
An exact upstream source revision is not recorded, so this is not a release
qualification of the quantized artifact. The local API behavior was checked
against the [llama.cpp server documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

The two false negatives illustrate why the model must not override these rules:

- It labelled zero degrees of steering change healthy even while its reason
  acknowledged that zero does not exceed the required 18 degrees.
- It labelled a background-button activation healthy while confirmation was
  open, and its reason incorrectly described confirmation as closed.

The first attempt completed 14 requests, then a request timed out at 90 seconds.
That attempt and every response were retained. A continuation used an externally
pinned checksum of the completed responses, retained all 14 byte-for-byte and
requested only the four unfinished IDs. The prompts, gold and system instruction
were unchanged; no completed wrong answer was retried. Final scoring covers
exactly 18 observations. The timeout is a transport/execution limitation, not a
game defect or a model classification.

## Actual resource and latency scope

Completed model requests averaged **13.36 seconds**, including shared-server
queueing. The first attempt took 240.41 seconds including the timeout; the
four-case continuation took 90.15 seconds. These are separate attempt durations,
not a dedicated throughput benchmark. Other workloads were retained.

The same-host CPU predicate comparator averaged about **1.70 microseconds** per
predicate evaluation in a single small run. That measurement excludes evidence
verification, disk I/O and service transport. It is not directly comparable to
the end-to-end model request latency and is not a production capacity claim.

MSI reported about 13.35 GiB available system RAM before the first run and
13.24 GiB after completion. Aggregate GB10 utilization was 95–96% amid existing
work. `nvidia-smi` returned unavailable memory fields. Shared-process RSS and
lifetime high-water marks were recorded privately; neither measures the model's
entire unified-memory allocation or incremental GameLab GPU use. **GPU memory
consumption attributable to this evaluation remains null.**

## Additional preserved correction evidence

Separate deterministic runs recovered more evidence without changing the games:

| Environment | Preserved before | Corrected copy | Scope |
|---|---|---|---|
| Centrafrique: Seven Regions | 2/5 checks pass in both repetitions | 5/5 pass in both | Actual rules-engine modules with a shared deterministic state fixture |
| Bangui Biker | 4/5 checks pass in both repetitions | 5/5 pass in both | Actual production backing-ratio formula, evaluated in a Node VM |

Centrafrique reproduces AI action selection mutating the supplied dice RNG,
acceptance of negative RNG state in saves, and acceptance of duplicate map
edges. Legal reinforcement decisions and valid save round-trips are controls.
The old module came from a pinned Git snapshot, verified by Git blob hashes;
the corrected module is a preserved MSI snapshot identified by file hashes.
The fixture explicitly applies the same screenshot graph to both engines after
construction, since the older constructor does not accept a graph parameter.
Source/build parity with the latest game application is not inferred.

Bangui Biker's declared compact non-touch desktop requirement is a 2x backing
ratio at 600 × 800 CSS pixels and device pixel ratio 2. The old formula returns
1.5; the corrected formula returns 2. Four controls retain the compact touch
phone cap, wide-desktop ratio, low device ratio and large-canvas pixel budget.
This tests the exact source formula with explicit inputs. It does not establish
rendered image quality, browser integration, phone hardware or frame rate.
Product-intent labels still need owner review.

These are **10 additional comparison cases: four fail-to-pass assertions and
six healthy controls**, with two repetitions per version. Their shared run
report/harness conservatively joins them into one evidence group. They are
frozen separately, all test-only, and were not used in this model run:
`e376aa12358ace1a535049347f0f84bf010095715edd14f2a4b6a3472dbf6778`.
Together with the earlier pack, 25 comparison cases are retained; this does
not mean 25 independent defects or approved training examples.

## Reproduce with private evidence

```sh
python -m gamelab.native_state prepare \
  --evidence "$PRIVATE_EVIDENCE/original-fix-pack" \
  --expected-seal "$SOURCE_SEAL" --output "$PRIVATE_EVIDENCE/new-input-bundle"

python -m gamelab.native_state evaluate \
  --bundle "$PRIVATE_EVIDENCE/native-state-bundle" --expected-seal "$BUNDLE_SEAL" \
  --endpoint http://127.0.0.1:18003/v1 --model "$EXACT_SERVED_MODEL_ID" \
  --output "$PRIVATE_EVIDENCE/new-baseline-run" --execute

python -m gamelab.native_state deterministic \
  --bundle "$PRIVATE_EVIDENCE/native-state-bundle" --expected-seal "$BUNDLE_SEAL" \
  --output "$PRIVATE_EVIDENCE/new-comparator-result.json"
```

For an interrupted run, preserve it, reconcile server state and use a new output
directory with `--resume-from` and `--expected-resume-sha256`. The checksum is
of the prior `responses.jsonl`; it must be recorded independently. Continuation
retains every finished answer, including wrong/invalid answers. The evaluator
rejects another served model, modified bundles, changed prior answers and
nonlocal endpoints. Incomplete runs have no full-set accuracy claim.

The local platform suite passed **93 tests**, including ten tests for observable
predicates, answer separation, external seals, abstentions, model identity,
timeouts, lossless continuation and deterministic uncertainty.

The initial GitHub run also passed all 93 tests, then failed with a package
repository 403 during redundant browser dependency installation. CI now uses
the already required vendor-packaged Chrome directly. The same seeded browser
benchmark and Chromium sandbox requirement remain active. Playwright's separate
video encoder is installed explicitly so gameplay recording stays enabled.

The decision is to keep explicit predicates authoritative and reserve models
for investigation and reasoning that those predicates cannot resolve. More
independent, reviewed visual/temporal evidence is needed before a training
pilot is justified. These evaluated cases must not be reused as training data
while still presented as held-out evidence of improvement.
