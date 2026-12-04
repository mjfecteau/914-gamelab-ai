# Remaining implementation and acceptance

| Stage | Deliverable | Acceptance condition |
|---|---|---|
| Current preview | Trusted browser QA, queue, evidence, local accounts/dashboard | Executable platform tests, seeded-defect benchmark and complete UI/worker/download flow |
| MSI serving | Exact requested NVIDIA checkpoint, pinned ARM64 image | Available memory, container access, actual text/image/video-frame inference and resource/latency receipts |
| Knowledge production | PostgreSQL/pgvector + BGE-M3 | Dedicated DB, vector transport and non-owner RLS verified on MSI. BGE serving, calibrated retrieval precision and review workflows remain |
| Better gameplay | Game-specific read-only adapters and scenario objectives | Deliveries/progression, legal chess matches, territory turns and repeatable goal completion across seeds/personas |
| Visual QA | Approved YOLOX weights and visual baselines | Weight hash/rights audit, object-grounding labels, nuisance-variation controls, measured false-positive rates |
| GameLab-1 training | Rights-approved datasets; SFT/LoRA/imitation/RL as justified | Leakage-resistant held-out evaluation beats deterministic baseline at acceptable latency/cost |
| Customer intake | Build uploads/URL staging on dedicated disposable VMs | Malware scan, network isolation, resource caps, secret/mount isolation, tenant separation, encryption, deletion/recovery acceptance |
| Native workers | Android, Unity/Godot/Linux, then Windows/Steam/Unreal/iOS | Architecture-specific installation and actual device/build evidence; no emulation mislabelled as physical testing |
| Commercial control plane | External identity, teams/RBAC, invitations, billing and cost ledger | Independent security review, metering reconciliation, explicit authorization before real Stripe charges |
| Continuous QA | Signed GitHub events + staged artifact verification | Idempotent signed webhook, commit-to-build provenance, change selection, safe worker dispatch and release-status reporting |
| Human calibration | Optional compensated human playtesting | Consented feedback, calibrated entertainment/frustration predictions, compensated workflow authorization |

Do not mark these stages complete because interfaces, dependencies or configuration files exist. Each needs saved executable evidence. The supplied GitHub workflow self-tests this repository; it does not yet connect customer game repositories or build submissions. The regression-selection module is tested functionality, not an installed GitHub App.
