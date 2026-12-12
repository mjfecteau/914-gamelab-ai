# 914 GameLab AI

Developed by [914 Labs](https://914labs.dev/).

A working local-first browser QA foundation: accounts, tenant-scoped projects, durable campaign queue, seeded gameplay agents, repeatable assertions, screenshot/video/input evidence, structured bug reports, conservative release gates, historical intake, and interchangeable local model interfaces.

**Status: 0.1 engineering preview.** This is not a complete commercial service. Customer builds and arbitrary remote URLs are deliberately disabled until a dedicated worker VM and its isolation controls pass acceptance. No public deployment, payment activation, model fine-tuning, or general autonomous game-completion claim has been made.

On this Mac, run `./Start GameLab.command` from this directory for the fixture server, dashboard and worker together.

## Run locally

Python 3.11+ and a working Chromium sandbox are required. Tested Mac runtime versions are recorded in `requirements.lock.txt`; do not assume Mac-specific binary wheels are a Linux lockfile.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install '.[test,chess,vision]'
.venv/bin/python -m playwright install chromium
.venv/bin/python scripts/serve_build.py fixtures/seeded-game --port 9151
```

In another terminal, from the repository root:

```sh
GAMELAB_WORKER=1 .venv/bin/python -m gamelab serve --port 9140
```

Open [the local dashboard](http://127.0.0.1:9140/), create a local account, register a project and launch the Delivery lab benchmark. The worker repeats it twice and makes reports, screenshots and video available within the authenticated campaign view. An independent worker can also be started with `.venv/bin/python -m gamelab worker`. Do not run two dashboard instances on the same port.

The background worker is off by default. A queued campaign without a worker is visibly marked queued. All approved targets are operator-defined in `configs/targets.local.json`; registration never grants a submitted game host execution privileges. Existing game sources remain untouched.

## Execute and replay a campaign

Crazy TukTuk also has an operator-only Mac native benchmark for the existing Unity
player: `python gamelab/native_tuktuk.py --app '/path/to/Crazy TukTuk.app' --output
outputs/crazy-tuktuk-native/NEW-RUN-ID --trusted-first-party`. It repeats native
contracts, recovery fixtures and a naturally driven route, preserves hashed
evidence, and prepares pending visual-review cases. See the
[scope and results](docs/CRAZY_TUKTUK_BENCHMARK.md). It is separate from the browser
worker and does not imply customer-build isolation or trained AI gameplay.

```sh
.venv/bin/python -m gamelab run configs/seeded-healthy.json \
  --origin http://127.0.0.1:9151 --trusted-first-party
.venv/bin/python -m gamelab replay data/runs/RUN_ID/report.json --trusted-first-party
.venv/bin/python -m gamelab compare PREVIOUS_REPORT.json CURRENT_REPORT.json
```

`--trusted-first-party` is an explicit operator assertion, available only through the CLI; the public-facing API does not accept arbitrary execution targets. It is unsuitable for untrusted customer software. Replay sends the original actions; real-time browser/GPU scheduling and physics remain nondeterministic.

## Checks

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/detector_benchmark.py
node --check dashboard/app.js
# With the local API and fixture server running:
.venv/bin/python scripts/e2e_dashboard.py
```

The [10 December native fix comparison](docs/NATIVE_FIX_PAIRS_2026-12-10.md) adds repeated Crazy TukTuk recovery evidence and a controlled Blood & Crown modal-input reversion, with a private, test-only evidence validator: `python -m gamelab fix-benchmark --help`.

The [11 December evidence review and baseline](docs/NATIVE_STATE_BASELINE_2026-12-11.md) records 16/18 model-oracle agreement, two missed defects, an 18/18 deterministic comparator and ten additional preserved component comparisons. All remain test-only; no training ran. Use `python -m gamelab.native_state --help` for the answer-separated evaluation workflow.

The [primary Qwen readiness and offline owner review report](docs/QWEN_READINESS_2026-12-11.md) records pinned model/image metadata, interrupted weight staging, current launch blockers and the tested private review worksheet. It includes no primary-model inference or training result.

The [12 December owner-operated window](docs/MSI_QWEN_WINDOW_2026-12-12.md) adds journalled service restoration, detached launch, modality smoke checks and profile-bound telemetry evaluation. Installation and model qualification are reported separately.

Do not infer 914 game accuracy from the synthetic detector benchmark. See [actual results](docs/RESULTS.md), [architecture](docs/ARCHITECTURE.md), [operations](docs/OPERATIONS.md), [security](docs/SECURITY.md), [model/training plan](docs/GAMELAB-1.md), [historical lessons](knowledge/LESSONS.md), and [remaining work](docs/ROADMAP.md).
