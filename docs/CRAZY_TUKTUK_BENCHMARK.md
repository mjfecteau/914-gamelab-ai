# Crazy TukTuk native benchmark

Developed by [914 Labs](https://914labs.dev/).

This is a first-party Mac adapter for the existing Unity player, separate from the
browser worker and public API. It executes native physics and mission fixtures,
vehicle recovery fixtures, and the game's existing 45-second driving route. Each
suite runs twice. It does not install a model, rent a cloud GPU, change game
sources, or claim an AI has learned to drive.

```sh
python gamelab/native_tuktuk.py \
  --app '/path/to/Crazy TukTuk.app' \
  --output outputs/crazy-tuktuk-native/NEW-RUN-ID \
  --trusted-first-party
```

The equivalent integrated command is `python -m gamelab native-tuktuk` with the
same arguments. Use a new output directory every time. Run in a working Python
3.11+ environment with Pillow. The 5 December run uses the temporary environment
`/private/tmp/gamelab-native-20261205-env`, backed by the already-installed system
packages, because iCloud offloaded files from the project's `.venv` and other
source files. This temporary environment is not a portable dependency lock.

The adapter refuses to run while another Crazy TukTuk player is active. It has
an exclusive runner lock and a bounded timeout for each child. It terminates only
its own child process group on timeout or a handled interruption. Its explicit
trust flag is for the operator's own game, not arbitrary customer executables.

## Frozen scope

`configs/crazy-tuktuk-native.json` requires all three suites and two repetitions.
The runner expects the complete named assertion set: 20 contracts and 14 recovery
checks. Missing, duplicate, contradictory or unfamiliar assertion reports are
incomplete harness results, never a healthy control. A zero process exit cannot
make an unfinished route pass.

- Contracts: acceleration/braking/reverse, suspension, drift/hop/landing, solid
  collision, placement-based boarding/delivery, duplicate payment, pause/resume,
  touch mapping, timeout/restart, passenger restoration and camera proximity.
- Recovery: disturbed pose, real sidewalk, wall-bound steering and reverse,
  hydraulic landing and fast-turn recovery. Traffic and characters are disabled
  by the game's existing fixture, so these do not establish behavior in traffic.
- Delivery: the existing native deterministic controller physically drives a
  fixed route. At least one completed delivery, positive money, physical travel,
  native pickup/completion observations and a valid frame-time sample are needed.
  Bonuses alone cannot satisfy the fare oracle. This is not learned gameplay.

Save/load persistence is untested. Touch mapping in the Mac player is not physical
phone testing. Screenshot decoding and nonuniform pixels establish capture
integrity only; they do not establish acceptable rendering, animation or art.
Requested dimensions and actual capture dimensions are recorded separately.
Frame times include the game's cap and host load; they are not phone FPS.

## Evidence and model evaluation

Every campaign hashes all local app files before execution and again afterward.
`build-manifest.json` identifies the exact tested bytes. No embedded source commit
has been verified, so matching the app to the current source checkout is not
assumed. Retain raw reports and logs even when a suite fails or is interrupted.

`report.json` and `report.html` show per-attempt checks, coverage, errors, observed
metrics and screenshots. A repeated check failure remains a repeated check
failure with unknown root cause; a fixture or expectation may itself be stale.
An incomplete run never certifies a release.

`visual-review.jsonl` contains private image references with hashes, blind review
prompts and episode families. Numeric contract outcomes do not become visual
labels. Cases begin unreviewed, rights-unapproved, unassigned to a split and
ineligible for training. Keep related repetitions and frames together in splits.
Review both defects and healthy controls and freeze a held-out set before model
development. The first capture set is not enough to claim visual accuracy.

The existing primary evaluator remains `nvidia/Qwen3.8-27B-NVFP4`. A proposed
Qwen3.5-9B BF16 LoRA experiment on Vast is a separate candidate, not a deployed
replacement or an assumed trainable version of the NVFP4 checkpoint. On the
5 December read-only MSI preflight, port 8000 was unavailable and approximately
14 GiB unified memory was available. The existing Mistral service is not a Qwen
baseline. No unrelated job was stopped and no weights were loaded.

Only after reviewed visual cases and a qualified endpoint exist should the
offline classifier (`scripts/benchmark_model.py`) measure response validity,
precision/recall, false positives and latency. Fine-tuning then needs a separate
approved training pool and a measured benefit over the unchanged model and
deterministic checks. No such benefit is claimed here.


## Crazy TukTuk Vast baseline — 5 December 2026

The subsequent authorized cloud evaluation completed on Vast instance 64295326,
using an NVIDIA A100 80 GB and Qwen/Qwen3.5-9B revision
`c202236235762e1c871ad0ccb60c8ee5ba337b9a`. It evaluated all 18 saved native
screenshots in 226.24 seconds (mean case latency 11.27 seconds), producing 17
valid JSON responses and one truncated invalid response. Peak Torch allocation
was 17.83 GiB. This is inference only: no fine-tuning, trained checkpoint,
reviewed labels, detection accuracy or recall is claimed.

The model produced possible false alarms about arcade vehicle speed and confused
Bangui with French “banque” in the truncated response. These remain unreviewed
hypotheses. An initial optional Hub-kernel ABI failure was preserved; the successful
retry used PyTorch CUDA/SDPA with Hub kernels disabled. The downloaded archive and
all eight manifest files were checksum-verified, with all 18 input/output IDs matched.

The GPU was verified stopped afterward. Vast displayed $24.60 remaining from the
$25 credit (billing may lag). Stopped disk storage was quoted at $0.023/hour;
permanent destruction is awaiting user confirmation. Evidence and rendered report:
`outputs/crazy-tuktuk-vast/20261205-a100-evaluation/report.html`.
The earlier no-cloud statement describes the native benchmark's earlier stage.
