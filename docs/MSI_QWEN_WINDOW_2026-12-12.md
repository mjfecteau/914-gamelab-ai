# Owner-operated primary Qwen window — 12 December 2026

Historical installation notes follow. The [23 December recovery](QWEN_RECOVERY_2026-12-23.md)
supersedes the preparation-watcher launch path: finish staging first, verify the
checkpoint, then start a fresh owner-operated window without that coordinator.

The exact NVIDIA model is still undergoing installation and qualification.
Prepared operator code and a staged checkpoint are distinct from a running,
validated model. No adapter or trained GameLab-1 checkpoint is claimed.

## Observed host constraint

The first current snapshot had about 1.1 GB available memory and almost full
swap. Previous-boot logs contain NVIDIA out-of-memory allocation errors; those
entries do not alone establish the reboot cause. The current boot was stable
for over ten hours. A single low-priority downloader uses a configured 128 MiB
cgroup memory limit, no swap and a host-memory admission floor. Actual cgroup
readings can transiently exceed the configured limit; process RSS and cgroup
memory are distinct. A DNS-failed attempt and a later memory-floor stop were
preserved, with verified full files and unverified partials distinguished.

The owner explicitly approved a temporary window for four existing inference
services and supplied administrator authentication in Terminal. A separate preparation controller using the same journalled window routine
provided headroom while installation was pending. That pause recovered about 118 GiB available memory. No unit was enabled, disabled,
masked or edited. The first foreground image pull was interrupted by a
terminal/SSH hangup before inference began. Its restoration watcher returned
all four saved running states, including the service that was running while
its unit remained disabled. Installation uses a corrected detached launcher. `scripts/guard_qwen_preparation.py`
provides the parameterized preparation watcher: it holds the original service
states until the operator finishes and model cleanup is verified.

## Bounded operator

`scripts/run_qwen_baseline_window.py` is plan-only without `--execute`. The
execution path needs owner-provided administrator authentication and an external
SHA-256 binding a private list of explicitly approved user services. It uses
only the approved account's user service manager; no persistent Docker group or
sudoers grant is installed. Root container control is confined to this run.

The current operator first requires a complete checkpoint receipt and verifies
every asset, then checks ARM64/GB10 and Docker admission and installs the pinned NVIDIA
ARM64 image. It verifies assets
against upstream content fingerprints, validates the externally sealed baseline
and checks the chosen loopback port. It records service states before pausing,
rechecks memory after allocations are released and retains NVIDIA's 0.60 GPU
memory budget. Vision is enabled. The candidate remains an unqualified change
to the [NVIDIA reference](https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/models/qwen/qwen3.8-27b/dgx-spark/linux/vllm/128gb/nvfp4/recipe.yaml):
8K context, two sequences, no DFlash, restricted container capabilities and
loopback publication.

Only the sixteen public model assets are individually mounted read-only.
This lets the image read them without widening the private host directory's
permissions or hiding NVIDIA's prebuilt kernel/autotune caches under
`/root/.cache`. No personal home, credentials, Docker socket or unrelated source
project is mounted.

A verified `timeout` executable bounds the model container to 45 minutes. Each
container has a unique name and ownership label; lost launch responses still
trigger cleanup of the named instance. Model shutdown must be verified before
competing models are restored. If that proof fails, restoration is deferred and
recorded to avoid memory overcommit. Forced process kills and host power loss
still require reconciliation; a journal is not a power-loss recovery guarantee.

## Modalities and sealed comparison

The synthetic smoke suite has one text check, opposite-color image controls and
both temporal color orders in native MP4 `video_url` requests. It exercises
actual video decoding, not a list of image messages. The request format follows
the [vLLM multimodal API](https://docs.vllm.ai/en/stable/features/multimodal_inputs/).
Passing these narrow checks does not establish game visual accuracy or audio
support. Audio is not tested.

The native telemetry comparison retains the existing sealed 18 inputs and
gold separation. The new explicitly recorded `vllm_qwen_nonthinking_v1` request
profile uses the [documented template option](https://docs.vllm.ai/en/stable/features/reasoning_outputs/)
to disable thinking and omits the llama.cpp-specific cache flag. The legacy
profile and its request hashes remain unchanged. A continuation cannot change
profiles or replace already completed answers.

Requests remain bounded and persist each completed answer. Accuracy is withheld
for incomplete runs. GPU measurements use only NVIDIA-reported processes whose
cgroup belongs to this container. Their sampled maximum is not a CUDA allocator
lifetime peak or complete unified-memory accounting; unavailable readings stay
null. Docker cgroup memory, host memory and GPU readings retain separate labels.
A dedicated Qwen window and the earlier shared Mistral service have different
load and request profiles, so latency is not a controlled speedup comparison.

## Detached launch

Run `scripts/start_qwen_background.sh --output-root PRIVATE_DIR --` followed by
the explicit operator arguments: service plan and hash, weights, sealed bundle
and synthetic fixture paths, plus `--confirm-service-pause`. Administrator authentication occurs only in the
owner's terminal. The transient root service survives the launching SSH session,
has a three-hour outer runtime budget and has no enabled boot persistence.
Keep source, service plans, output and case records private. The source code
and aggregate receipts can be public.

## Evidence review and validation

All 25 retained comparisons were rechecked without changing either frozen test
seal. Fifteen native comparisons retained matching repeated execution/build
provenance. Forty raw component assertions independently reproduce the ten
Centrafrique/Bangui Biker comparisons. The deterministic telemetry comparator
again matched all 18 supported observations. Six native comparisons still lack
fields needed for complete telemetry-only classification and remain excluded.
These are machine checks, not new gameplay runs, independent training examples
or human approval. Human-reviewed and training-approved cases remain zero.

All 120 local platform tests passed, including partial-stop restoration,
cleanup-failure deferral, lost-launch cleanup, explicit ownership boundaries,
profile-preserving resume and per-container resource attribution. A tiny
unprivileged systemd probe confirmed detached execution survives its starting
SSH session. These tests do not qualify Qwen inference; actual run receipts are
required separately.

The reusable `scripts/stage_primary_qwen.py` mirrors the exercised bounded
stager. Give it a new `--output` directory for each attempt and the intended
`--weights` directory. Run it with `systemd-run --user` under
`MemoryMax=134217728`, `MemorySwapMax=0`, a low CPU/I/O weight and an outer
`RuntimeMaxSec=4200`. It refuses an uncapped cgroup, pins the public revision
and content metadata, verifies existing full files, resumes only a matching
HTTP range and retains incomplete parts. Every attempt has a separate receipt;
there is no automatic retry after a host restart or a memory-floor stop.
