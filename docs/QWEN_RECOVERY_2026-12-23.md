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

## Actual recovery result

All sixteen checkpoint assets, totaling 21,944,962,547 bytes, completed staging
and independent readback. The owner-authenticated operator inspected the exact
Linux ARM64 image and passed an initial resource preflight with 106,271,412,224
available bytes. Its final volatile-admission check then aborted before model
launch. The executed version did not retain that final snapshot, so the exact
failing condition is unrecorded; a later low-memory observation cannot prove
which condition failed at that earlier instant. The updated operator records
both the final state and precise blockers before that gate.

The run paused one previously approved active service and restored its saved
running state. The three currently disabled/inactive services stayed that way;
there were no restoration errors or unit-configuration changes. No model
container, modality smoke test, primary Qwen QA answer or training run occurred.
See the [aggregate receipt](receipts/qwen-recovery-20261223.json). A dedicated
resource window and a fresh authenticated run remain necessary.

## Dedicated GPU handoff

`gamelab.gpu_reservation.Reservation` cooperates with an existing GPU flock
and markdown allocation slot. It books only an empty slot, preserves unrelated
queue text and releases only its own booking. Acquisition is nonblocking so a
bounded caller can wait for the current render to finish without killing it.
It does not enforce exclusion against applications that ignore the protocol.

The private dedicated-window monitor binds the reservation to one explicit
operator run and systemd unit. It checks idle generation queues before declaring
the reservation ready. The owner launcher and monitor serialize the
authentication-deadline handoff, and the launcher rechecks the held booking
after authentication. Only the operator's separately hashed service plan can
pause services; the reservation library changes no services or account access.
Cleanup is checked before normal booking release. Forced process kills, host
power loss or changed booking ownership require separate reconciliation.
