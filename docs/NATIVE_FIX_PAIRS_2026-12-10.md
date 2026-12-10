# Repeated native fix evidence — 10 December 2026

GameLab now has freshly executed before/after evidence, rather than relying only
on historical descriptions of corrections. The first pack covers two related
groups of checks; repeated runs and individual assertions are not independent
training examples. No model was trained or evaluated in this work.

| Environment | Failing comparison | Corrected comparison | Evidence scope |
|---|---|---|---|
| Crazy TukTuk | Five of ten shared recovery assertions failed in each of two runs | Ten shared assertions passed in each of two runs; four additional after-only assertions also passed | Two preserved native Mac builds; actual physics fixtures |
| Blood & Crown Chess | One of five component assertions failed in each of two valid runs | Five of five passed in each of two runs | Controlled reversion of the modal-input guard in a copy of the preserved player; identical native integration probe in both copies |

The pack contains **15 comparison cases: six fail-to-pass assertions and nine
healthy controls**, grouped conservatively into **two evidence families**. The
five TukTuk assertions cover four physical scenarios, including two assertions
about the same sidewalk trial. All cases are reserved for tests. Human label
approval, commercial training-rights review and training eligibility remain
unset. These counts do not establish model accuracy, recall or false-positive
rates, nor do they establish six independent defects.

External seal for the private held-out pack:
`0ac5a64c4bfc77d76c9ea75b105b28432beb14cf15b6250d564e58e3295a21ed`.

## Crazy TukTuk

The preserved failing executable and game assembly match the historical failing
run. This fresh comparison uses a preserved later corrected build, rather than
claiming it recovered the exact historical first-after binary. The baseline
assembly is `3ece773c8c06e17cc700f9963ca678e10a959675684797856afed8cec2167189`;
the later assembly is `e2a220fbb49b6235420acf2f399a9a3bc4f1b762b224db4f3a502b89261300c9`.
Full locally resident bundle manifests were hashed as well.

The five failing assertions concern disturbed-pose upright recovery, leaving a
solid 20 cm sidewalk, retaining drive after sidewalk traversal, steering with
the nose against a wall, and driving away upright after a hydraulic landing.
The preserved baseline also passed five checks in both runs. Those include
motion after disturbance, the wall boundary, reverse exit, actual hydraulic
lift and continuous pedestrian-collision configuration.

The compiled recovery harness was inspected with the installed Unity
Mono.Cecil library. All 22 helper methods were identical. The shared coroutine
body and tail matched after accounting for added resume states, exact branch
target offsets and a renumbered platform-reporting local. The later build's
four extra fast-turn assertions are excluded from paired coverage. No assertion
was treated as passing because it was absent from the older player.

Actual platform: Apple M5, OSXPlayer, 1440 × 900, render scale 0.85. This is
controlled fixture execution, including an explicitly injected disturbed pose.
It does not prove spontaneous tipping in every ordinary turn, phone behavior,
or unrestricted gameplay quality. Original app bytes and user save data were
preserved.

## Blood & Crown

The original pre-fix native binary has not been recovered. Instead, a separate
copy of the preserved corrected 0.3.5 player was used for a **controlled fix
reversion**. The corrected original assembly hash is
`a39215fdb1767997ea163770db82c5d4e494201bf984a0e05d3947aa1310fdf9`.
No source repository, original app, saved match or game PR was changed.

The comparison removes only the 12 compiled instructions that apply the modal
guard to `RoyalButton`; a second copy retains that guard. Both copies run the
same probe against the production button method during native `OnGUI` repaint,
with injected mobile-tap state. Byte manifests confirm identical probes and
all other asset bytes. Compiled method comparison confirms the guard is the
only method difference between the two variants.

With the guard reverted, a background button wrongly accepts and consumes a
tap while confirmation is active. With the guard present, that action is
blocked. Four controls pass in both: confirmation-owned action, normal action
with no confirmation, disabled action, and a tap outside the button.

This is native component integration at 1280 × 800 on Apple M5. It does not
exercise the full restart-confirmation workflow, chess legality, mounted
animation, a browser or a physical phone. Captures show runtime context after
the probe; they are **not pixel labels for the modal defect**. The initial
serialization calibration and one timed-out attempt are retained and excluded.

## Use the evidence validator

Keep manifests, logs, captures, compiled audits and reports in a private local
directory. Each pair manifest pins its protocol, oracle review, both build
identities and at least two completed raw-report/receipt pairs per build.
Keep the manifest checksum separately from the editable directory.

```sh
python -m gamelab fix-benchmark \
  --pair "$PRIVATE_EVIDENCE/tuktuk-pair.json" "$TUKTUK_MANIFEST_SHA256" \
  --pair "$PRIVATE_EVIDENCE/blood-modal-pair.json" "$BLOOD_MANIFEST_SHA256" \
  --output "$PRIVATE_EVIDENCE/new-heldout-pack"
```

The validator checks actual artifact bytes, report/receipt equality, pinned
builds, shared coverage, process exits, runtime-error logs, environments and
repetitions. It recomputes the modal probe's assertion from measured activation
and tap consumption. It requires a pinned oracle-review record; it does not
independently prove that an operator's compiled-code audit or underlying game
requirement is correct. Changed files, incomplete runs and inconsistent
results cannot become confirmed fixes. Flaky comparisons stay inconclusive.

Cases sharing evidence or an issue family stay together, and this command
reserves every case for tests even as more families are added. The sealed
manifest binds case bytes and split assignments. Existing packs are never
overwritten. Training and human-review flags remain false. Prior frozen review
packs remain separate and unchanged.

The full local platform suite passed **83 tests**, including seven new evidence
validator tests. Game runtime evidence and code audits are retained privately;
the reusable validator, synthetic validator tests and this aggregate report
are public. The synthetic unit fixtures are not game-performance evidence.

## Next qualification

Review requirements and labels, obtain genuinely independent game scenarios,
recover original Blood & Crown failure evidence and capture complete workflows.
Add explicit model false-positive judgements with human review before reporting
an AI detector's accuracy. Context screenshots alone do not support every
physics or input-state label in this pack. Use telemetry-supported examples for
state reasoning and separately reviewed visual labels for visual training.

The MSI read-only resource check observed ARM64/GB10, about 13 GiB available
system memory and 95% aggregate GPU utilization from existing work. GB10
`nvidia-smi` reported GPU-memory fields as unavailable; these are not incremental
GameLab allocations. No model was loaded, trained or substituted. Deterministic
tests already resolve these particular checks, so fine-tuning is not justified
by this pack alone.
