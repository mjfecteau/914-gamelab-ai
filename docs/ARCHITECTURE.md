# Architecture and evidence contracts

The control plane is FastAPI with a responsive buildless dashboard. Python minimizes toolchain duplication with ML workers. A Next.js frontend and Redis are unnecessary for this preview: durable relational queue leases handle a bounded worker. The same Store interface supports SQLite local mode and PostgreSQL via psycopg. PostgreSQL/pgvector persistence, vector transport and non-owner RLS are verified on MSI; BGE embedding retrieval still needs its local model endpoint. SQLite remains the offline development default.

```mermaid
flowchart LR
  D[Authenticated dashboard] --> A[FastAPI / tenant scope]
  A --> Q[Relational campaign queue]
  Q --> W[Worker supervisor / timeout]
  W --> B[Trusted browser agent]
  B --> E[Screenshots / video / inputs / logs]
  B --> R[Slow local reasoning provider]
  R --> M[MSI inference via loopback / SSH]
  E --> V[Repeated assertions / conservative gate]
  V --> K[Reviewed knowledge / pgvector]
```

Fast agents use deterministic menu exploration and persona-dependent input policies. These are heuristics, not trained RL policies and not general game understanding. Slow strategic providers receive bounded observations and screenshots and return schema-validated actions. They cannot execute scripts, shell commands, navigation tools, or file reads. Screens and historical text remain untrusted data. Model errors produce a degraded campaign, not a confirmed game defect.

The primary provider is `nvidia/Qwen3.8-27B-NVFP4` behind a local OpenAI-compatible vLLM API. The provider accepts images and timestamped sampled frames from video; native video-token processing has not been qualified. Model choice and provider are separate from gameplay adapters. No paid API fallback exists. The existing MSI Mistral provider is a labelled compatibility exception, not a silent primary-model replacement.

Campaign specs preserve game/version, supplied build hash, source commit when known, viewport, persona, seed, setup, controls, expected assertions and release criteria. Assertions execute twice in independent browser contexts. A failure repeated twice is a confirmed failure of that explicit oracle. It is not proof of an inferred root cause. Visual differences, model hypotheses, failed automation actions, network-policy effects and incomplete loading remain separate observations or harness failures.

Every confirmed finding contains an ID, fingerprint, severity, priority, version, environment, evidence, input replay path, expected/actual behavior, frequency, logs, proposed investigation and confidence. Reports use conservative wording. Baseline comparison distinguishes newly seen, recurring, not reproduced and not retested; a missing finding is not automatically a fix.

Scores are passing checks divided by executed checks, with equal category weights and explicit evidence references. Untested categories and release-readiness numeric scores remain null. Required categories must have coverage; a high-severity confirmed failure or incomplete execution prevents acceptance. Passing configured checks is not whole-game release approval.

Knowledge is structured and tenant-scoped. Historical assistant claims enter quarantine. Machine-reproduced assertions retain their evidence and are searchable as verified test facts. Reviewer decisions track fixes and false positives. Only rights-approved, reviewed examples with evidence enter training splits. Vector retrieval indexes verified/fixed records only; lexical retrieval is an explicit local fallback.
