# Operating GameLab

Run commands from the repository root. Local data is under `data/` and is ignored by Git. Do not put credentials in campaign specs, command lines, Git, screenshots or reports. `.env.example` documents environment names but is not loaded automatically; export selected settings in the current process or use an operator-managed environment file.

The API binds loopback. Start build servers only for your trusted first-party game snapshots. Edit `configs/targets.local.json` with the exact origin/build version and game-specific readiness/assertions. A server for a site root and a server for a `/play/` directory use different paths; check which you staged. No source game is patched to make the harness pass.

Queue: `queued` becomes `running` under a single atomic lease. Each campaign runs in a subprocess with a 20-minute wall-clock limit; expiration is an interrupted job requiring reconciliation. The system does not automatically repeat an interrupted job. Preserve logs and evidence, verify whether any process is alive, then enqueue a new campaign only when duplication is ruled out. Failed screenshot collection or browser launch is a worker/harness failure, not a confirmed game defect.

MSI project: `/home/mfecteau/projects/914-gamelab-ai`. CPU dependencies are in its own `.venv`; existing Playwright/browser installations are reused without modifying the Bangui QA lab. Set `PLAYWRIGHT_BROWSERS_PATH=/home/mfecteau/projects/bangui-biker-qa-lab/browsers` if using those binaries. The downloaded Chromium sandbox was blocked, but the existing ARM64 vendor Chrome is now verified on MSI. The engine automatically selects installed Google Chrome on Linux/Mac; `GAMELAB_CHROMIUM` remains an explicit override. Keep the existing Playwright browser path for its FFmpeg video helper. Do not add `--no-sandbox`.

MSI inference preflight: `python scripts/probe_worker.py` and `python scripts/start_msi_vllm.py`. They are read-only by default. Preserve busy GPU services. When capacity and container access are available, stage and hash the intended checkpoint under MSI `/home/mfecteau/Models/GameLab/`, verify the image manifest is ARM64, pin its digest and revision, then run the candidate with `--execute`. The launch publishes only `127.0.0.1:8000`. Access it from Mac through an SSH loopback tunnel. Never expose vLLM or the MSI directly to the internet.

PostgreSQL: the optional Compose profile defines a loopback-only pgvector database with a unique operator-provided password. Verify its ARM64 image before installation. Set `GAMELAB_DATABASE_URL` for that dedicated database, initialize the Store and run `.venv/bin/python scripts/migrate.py`. Do not point this at an unrelated existing database. Configure a non-owner service role and scoped RLS transactions; keep the queue operator separate. A real PostgreSQL/pgvector integration has passed on MSI with non-owner RLS; the default stays SQLite for offline operation.

Reports: JSON is canonical; Markdown is a shareable summary. The dashboard requires authentication for evidence and downloads. JSON includes environment, input recordings, tested assertions, model failures, evidence and coverage. Record source hashes before benchmarking and retain the original snapshot. Never overwrite visual baselines automatically. Compare equivalent versions/resolutions/strategies; visual differences require review.

Model service substitution is explicit through `GAMELAB_REASONING_URL` / `GAMELAB_REASONING_MODEL` and registry approval. There is no network fallback. The existing MSI Mistral service can be evaluated through its loopback OpenAI-compatible API for a labelled exception; it must never be reported as NVIDIA Qwen/vLLM. BGE embeddings use their own endpoint.

`scripts/retention.py` prints candidates only and deletes nothing. Preserve project history, the external storage maps, original evidence, archive indexes and search helper. Local generated runs are not independent backups. Record material new data/dependency/model placement in both authoritative storage-map files, retaining their other entries.

A dedicated rootless PostgreSQL 16.15 / pgvector 0.6.0 preview is staged under `/home/mfecteau/projects/914-gamelab-ai/infrastructure/postgres/`. Official Ubuntu ARM64 packages were downloaded and extracted, not installed system-wide. The generated private copy of `vector.control` points to its relocated library; its original and source packages are retained. Restart with `scripts/bootstrap_postgres_user.py --root infrastructure/postgres --execute`. `connection.json` is 0600 and never committed or printed. Do not copy it to the Mac or put its URL in shell arguments. PostgreSQL listens only on MSI loopback 9143; use an SSH tunnel and a protected process environment if connecting from Mac. `scripts/check_postgres.py` is an operator-only integration test and provisions the separate non-owner test role. This is a preview cluster, not a qualified commercial database service.

## Private owner review worksheet

Use `python scripts/build_owner_review.py --help`. Supply private case JSONL
files, a locally downloaded Bootstrap 5.3.9 stylesheet matching the pinned SRI,
and a new output directory outside Git. Optional media JSON contains a
`collections` array with titles, notes and `assets` (`path`, `sha256`, `label`).
The worksheet copies only checked JSON/log/text reports and selected media;
keep the entire output private. Open `index.html` locally, inspect the evidence,
record labels and source rights, then export before closing the tab. Exporting
does not update a sealed pack, authenticate an owner, or approve training.

The pinned [Qwen readiness report](QWEN_READINESS_2026-12-11.md) documents the
operator gate. After any disconnect, reconcile the process, boot state, partial
bytes and receipts before resuming a download. A partial file is not a model.

The [owner-operated MSI window](MSI_QWEN_WINDOW_2026-12-12.md) provides a detached
launcher and preparation guard. Record active user-service states before any
approved pause; restore them only after the owned model container is stopped.
Do not use a foreground SSH connection as the lifetime of a long installation.
