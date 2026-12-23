# Primary Qwen recovery — 23 December 2026

The December 12 coordinator expired without a launch pointer. A separate later
operator receipt records the pinned Linux ARM64 image, but remains in
`waiting_for_verified_weights`. A December 23 live check found no corresponding
active systemd operator unit. Its termination cause is unverified. The earlier
receipts are preserved; an incomplete phase is not evidence that a job is alive.

## Stage before launch

Resume the public pinned checkpoint using `scripts/stage_primary_qwen.py` in a
fresh output directory under its existing 128 MiB/no-swap, low-priority cgroup.
Keep the staging lock and all partial/full-file content checks. This step loads
no model and pauses no applications. A completion receipt is issued only after
all sixteen assets match the reviewed upstream fingerprints.
Verified public assets receive mode 0644 so the restricted container can read
the individual bind mounts even when staging uses a private umask. The parent
directory remains private; unverified parts and unrelated files are not changed.

The background launcher now verifies the complete checkpoint before asking for
administrator authentication or creating a benchmark run. The operator repeats
the verification before Docker installation or service interruption. An absent,
incomplete or modified checkpoint fails promptly; the operator no longer waits
an hour for another process to produce a receipt.

Start a fresh operator only after staging completes. Use the existing explicit
service plan, pinned image and sealed 18-input telemetry bundle. Do not restart
the expired preparation coordinator or attach it to a stale receipt. The
operator's own journal records current service states and restores those states;
December 12's running/enablement states must not override later changes.

## Admission and evidence

The 85 GiB available-memory gate is a conservative local policy, not a measured
minimum for this model. Leave that gate intact until a controlled measurement
supports a reviewed change. Current unrelated applications and generation jobs
must not be stopped merely because they consume memory. Administrator
authentication remains in the owner's terminal; no persistent Docker permission
or account change is part of recovery.

Five synthetic text/image/native-video checks precede the sealed telemetry
benchmark. Record actual failures and resource samples. Staging, mocked tests
and an ARM64 image inspection do not establish inference, multimodal quality or
a trained GameLab-1 adapter. No new training result is claimed by this recovery.
