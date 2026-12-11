# Executed results · 2026-12-04

This is an engineering-preview acceptance record. Saved summaries are under `docs/receipts/`; full private screenshots, video, inputs and logs remain in `outputs/` and `data/runs/`. No primary NVIDIA-model inference, fine-tuning, Stockfish run, BGE inference, untrusted-customer isolation acceptance is claimed.

| Check | Actual result | Scope |
|---|---|---|
| Platform unit/integration/security/reliability checks | 26 passed | Tenant isolation, auth/logout, local target policy, traversal, queue concurrency/recovery, knowledge/training gates, hypothesis handling, scoring, chess-library legality, image comparison, model action validation, regression selection and webhook HMAC helper |
| Seeded detector benchmark | 3/3 known defects detected; 0 false positives in 1 healthy control; two repeats per case | Negative score, frozen timer, uncaught exception; not a real-world accuracy estimate |
| Input replay | Negative-score case replay completed with 8 recorded actions; repeated defect retained | Run `9ceb9951d96fc0419cb817af`; real-time scheduling still nondeterministic |
| Dashboard E2E | Passed | Local account, project, queue, real worker execution, authenticated JSON report download, gameplay video, desktop and 390px mobile, registry truthfulness, visible 914 Labs credit; zero JavaScript errors / no page overflow |
| PostgreSQL/pgvector on MSI | 6 integration checks passed | PostgreSQL 16.15 ARM64 / pgvector 0.6.0 from isolated official Ubuntu packages: persistence, scoped Store, non-owner default-deny/cross-tenant RLS, 1024-dimensional index and cosine retrieval. Embeddings are a labelled deterministic fixture; BGE inference remains untested |
| Local API concurrency | 100/100 HTTP 200 responses, 10 threads | 5.18 s total; median 0.47 s, p95 1.05 s including client setup; no production capacity claim |
| Bangui Biker render88 browser campaign | Completed, configured gate passed | Run `46d8f186b9a0e25eb5ad1e87`; 2 repeats, 16 input steps each, visible game canvas/nonnegative score/no uncaught exceptions/document load. No delivery/level-completion or whole-game release claim |
| Blood & Crown 0.3.5 candidate browser campaign | Completed; gate **insufficient coverage** | Run `82d28a8b9f817bfd249021ae`; 2 repeats, actual ready signal and 32 prepared figures; load/interface checks only, no full chess match or animation coverage |
| Centrafrique 0.9.1 MSI snapshot browser campaign | Completed, configured gate passed | Run `17a1b9054bd8807b4ac20647`; 2 repeats, Quick Play, visible SVG map, reinforcement text, no uncaught exceptions/document load. Static build on MSI, sandboxed Chromium on Mac through loopback SSH tunnel |
| Direct MSI sandboxed browser | Detector: all 3 seeded defects / 1 healthy control passed; Centrafrique: 2 repeats passed configured checks | Existing ARM64 Google Chrome 155.0.8059.39, browser sandbox enabled. Centrafrique run `0bc15ab7d8149a1821f09346`; no SSH browser fallback used in this sample |
| Centrafrique rules/input suite on MSI | 19/19 supported checks passed | New isolated copied-source checkout, Node 22.23.5 ARM64; 18 seeded AI-vs-AI simulations also completed. A broader run's legacy missing-module failure is retained separately |
| Crazy TukTuk | No new native gameplay run | Historical source-attested 17 rule checks and known reference failures reviewed. No supported browser build/native worker was qualified in this phase |

Game reports include small narrow sets of assertions. No failed game oracle was confirmed in the accepted real-game browser samples. This does not establish absence of defects. Performance, audio, memory leaks, multiplayer, translations, difficulty, full progression, physical devices and enjoyment remain largely unevaluated.

The first Bangui run had a screenshot timeout and is `incomplete`; another follow-up had a duplicate menu click and is `degraded`. The first Blood & Crown run used an obsolete Start-button assumption and is `incomplete`. These are preserved harness results and excluded from acceptance. The corrected harness uses the game's readiness signal, skips already-executed setup controls and reduces trace overhead. It did not change any source game to obtain a pass.

## Local model evidence

The MSI's existing Mistral Small 3.2 24B Q4_K_M service was already loaded and advertised vision capability. No new weights were downloaded. This is a documented compatibility exception, not the requested NVIDIA primary model.

Initial two-image classification returned invalid JSON twice, averaging 4.01 s. Explicit structured JSON returned valid correct answers on both synthetic images, averaging 2.54 s, with zero observed false positives in the single healthy case. The sample is too small for a general accuracy claim; substantial prompt-cache reuse is recorded in token usage.

Synthetic multimodal campaign `154b33fc7612ab1b8694d049` completed with four actual MSI model calls and real browser inputs. Its first synchronous implementation sent growing frame-timing arrays and produced unnecessary prompt/latency growth. The subsequent asynchronous campaign `27a7bf7043ff5cd6f80dca19` completed in 32.41 s, with 60 gameplay steps plus setup actions and three model responses (7.35–10.19 s, 1,451 prompt tokens each). One response was applied during gameplay; two arrived after their input loops and are marked not applied. It uses a separate strategic thread, bounded screen data and uninterrupted fast input; see `multimodal-campaigns.json` for call details. Late responses are never presented as executed actions.

MSI preflight measured Linux aarch64, GB10 compute capability 12.1, driver 580.178.04, about 24.97 GB available system memory and 2.826 TB available disk at that snapshot. Existing GPU compute processes reported allocations including 28,156 / 7,490 / 7,696 / 170 / 14,887 / 35,563 MiB. These are shared existing-process observations, **not** GameLab incremental GPU memory. GPU total/used memory counters were unavailable on GB10; no invented per-request value is supplied.

Exact NVIDIA Qwen3.8 NVFP4 serving is blocked by container permissions, current memory headroom, unstaged weights and unpinned image/model revisions. The downloaded MSI Chromium initially failed closed; the installed vendor Chrome was later verified with its sandbox enabled. No host protection was weakened and no unrelated AI job was stopped.

## Knowledge and training

330 game-root sessions inspected; 95 QA candidates quarantined after privacy/relevance filtering. Catalog: 1,232 artifact references, 233 skipped placeholders/symlinks. Three selected historical source reports were copied/readback-hashed into private evidence extracts. Historical claims are not automatically promoted to verified defects or training examples.

A first small text dataset contains 15 deduplicated structured facts from seven complete repeated QA runs, with game-disjoint splits of 11 train / 2 validation / 2 test. These are generated oracle facts with machine review, **not human-reviewed multimodal gameplay demonstrations**. Structural dataset gates pass, but the dataset is marked insufficient for model training. SFT execution refuses fewer than 100 training records. No training was performed, because deterministic testing already handles these cases and there is no demonstrated benefit from fine-tuning.

All model registry metrics point to measured narrow scopes or remain null. NitroGen is quarantined and rejected by the commercial provider gate. No checkpoints, customer data or private historical sessions were pushed to GitHub.

The current MSI memory snapshot later fell to roughly 14 GiB available while existing services remained active. No additional BGE model or training environment was loaded into that constrained budget. The existing sentence-transformers installation was discovered but left unchanged.

GitHub CI initially passed all 26 platform checks but failed to launch downloaded Chromium under the Ubuntu runner sandbox policy. Using the runner's installed Chrome resolved it without disabling sandboxing: [run 47352452018 passed](https://github.com/mjfecteau/914-gamelab-ai/actions/runs/47352452018). Local launcher testing also now uses automatic installed-browser selection; no browser environment override is required on the verified Mac/MSI.

Dataset preparation follow-up: a private evidence review pack contains 134 pending candidates (35 runtime candidates across 18 scenario families, 95 historical assistant claims, two reported fix candidates and two historical stock failures). It references 81 hashed readable files and excludes three incomplete/degraded runs. No new training approval, human review or split assignment is inferred. The platform suite now has 31 passing tests, including five checks for review quarantine, missing evidence, historical-fix limitations, preservation of existing review packs and exclusion of harness failures. See DATA_COLLECTION_PLAN.md for the collection and held-out evaluation workflow.

## Crazy TukTuk native benchmark — 5 December 2026

The new first-party Mac adapter completed six native runs against the existing
player: two contract suites, two recovery suites and two 45-second naturally driven
routes. All required attempts produced valid reports without detected runtime
exceptions. Across 82 executed checks, 74 passed and eight failed: four contract
expectations failed in both repetitions (boarding depart, destination payment,
timeout transition and camera proximity). These are reproduced check failures
with unestablished cause, not four independently confirmed game defects.

Recovery passed 14/14 checks in both runs. Each natural route passed 7/7 checks,
physically travelled about 385.6 metres and completed one delivery. Reported money
was 1,324 / 1,326 XAF, including any bonuses. Mean frame time was 17.21 / 17.05 ms
on Apple M5 at a requested 1440×900; these are capped Mac samples, not phone FPS.

The complete 173-file app manifest (3,994,736,605 bytes) was unchanged before and
after execution. Build digest:
`7452c71a16e23a7308f25ffdd0d58eba3a6888d8cd1b8091a900c1acbff24839`.
Source/build parity is not inferred. Eighteen actual native screenshots were
captured; their review queue has no automatically approved visual labels, rights,
training eligibility or split assignments. The full Python suite passed 64 tests,
including 14 new native-runner checks, after the missing chess dependency was
installed into the temporary verification environment.

Evidence: `outputs/crazy-tuktuk-native/20261205-baseline-02/report.html`, its JSON,
raw suite reports, player logs, screenshots, build manifest and unit-test receipt.
The interrupted `20261205-baseline-01` remains separate and excluded from final
acceptance. No source game was modified or rebuilt.

The read-only MSI check found the primary Qwen endpoint unavailable and about
14.2 GiB unified memory available. No Qwen visual baseline, fine-tuning, cloud GPU
rental or training-accuracy improvement is claimed. This benchmark provides the
first actual native evidence for the next reviewed evaluation set; the earlier
browser-only phase's Crazy TukTuk limitation remains historically accurate.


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


## Repeated native fix evidence — 10 December 2026

The [native fix comparison report](NATIVE_FIX_PAIRS_2026-12-10.md) records two runs per build for Crazy TukTuk recovery and Blood & Crown modal-input integration. Fifteen held-out comparison cases contain six fail-to-pass assertions and nine healthy controls, conservatively grouped into two evidence families. Blood & Crown uses a controlled fix reversion, not a recovered historical failing release. The local platform suite passed 83 tests. No model training or model-accuracy result is claimed.


## Native telemetry/state baseline — 11 December 2026

The [evidence review and baseline report](NATIVE_STATE_BASELINE_2026-12-11.md) records 16/18 correct model classifications, two of four defects detected, zero false positives on 14 healthy observations and 100% decision coverage. This is machine-oracle agreement on a tiny correlated text telemetry/input-state set, not human-reviewed visual QA accuracy. An explicit deterministic comparator passed all 18. One timed-out request was reconciled; all 14 completed answers were retained and only four unfinished IDs continued. Ten additional component comparisons from Centrafrique and Bangui Biker were reserved separately for tests. No model training ran. The local platform suite passed 93 tests.
