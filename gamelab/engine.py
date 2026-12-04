from __future__ import annotations

import json
import math
import os
import platform
import random
import re
import secrets
import shutil
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from .domain import Action, CampaignSpec, CheckResult, Finding, digest, now
from .models import LocalModel, commercial_model
from .metrics import gameplay_metrics
from .scoring import score_run
from .security import validate_target
from .vision import compare_images

OBSERVER = """() => ({title:document.title, text:(document.body.innerText||'').slice(0,5000),
 buttons:[...document.querySelectorAll('button,[role=button]')].filter(e=>e.getClientRects().length&&!e.disabled).slice(0,60).map(e=>({id:e.id,selector:e.id?'#'+CSS.escape(e.id):e.hasAttribute('data-action')?'[data-action="'+CSS.escape(e.getAttribute('data-action'))+'"]':null,text:(e.innerText||e.getAttribute('aria-label')||'').slice(0,80),rect:{x:e.getBoundingClientRect().x,y:e.getBoundingClientRect().y,width:e.getBoundingClientRect().width,height:e.getBoundingClientRect().height}})),
 canvas:[...document.querySelectorAll('canvas')].map(e=>({width:e.width,height:e.height})),
 scrollWidth:document.documentElement.scrollWidth,viewportWidth:innerWidth,
 frames:window.__gamelabFrames||[],heap:performance.memory?.usedJSHeapSize||null})"""


def perform(page, action: Action):
    if action.kind == "key":
        page.keyboard.down(action.key)
        try:
            page.wait_for_timeout(action.milliseconds)
        finally:
            page.keyboard.up(action.key)
    elif action.kind == "click":
        page.locator(action.selector).first.click(timeout=2500, no_wait_after=True)
    elif action.kind == "touch":
        page.touchscreen.tap(action.x, action.y)
    else:
        page.wait_for_timeout(action.milliseconds)


class FastAgent:
    def __init__(self, spec):
        self.spec, self.rng, self.visited = spec, random.Random(spec.seed), set()

    def next_action(self, observation, step):
        # State exploration visits safe visible menu controls, then sends real input.
        for button in observation["buttons"]:
            key = button.get("selector") or button["id"]
            if key and key not in self.visited and re.search(r"play|start|continue|next|resume|quick", button["text"], re.I):
                self.visited.add(key)
                return Action(kind="click", selector=button.get("selector") or '[id="' + key.replace('"', '\\"') + '"]')
        if self.spec.persona.value == "mobile":
            buttons = [b for b in observation["buttons"] if re.search(r"go|steer|brake|move|attack", b["text"], re.I)]
            if buttons:
                b = self.rng.choice(buttons)["rect"]
                return Action(kind="touch", x=max(0, int(b["x"] + b["width"] / 2)), y=max(0, int(b["y"] + b["height"] / 2)))
        durations = {"beginner": 80, "casual": 150, "experienced": 250, "competitive": 350,
                     "speedrunner": 600, "explorer": 180, "adversarial": 900, "mobile": 200}
        return Action(kind="key", key=self.rng.choice(self.spec.allowed_keys), milliseconds=durations[self.spec.persona.value])


def check_assertion(page, assertion, screenshot):
    loc = page.locator(assertion.selector)
    actual = None
    try:
        if assertion.check == "count":
            actual = loc.count(); passed = actual == int(assertion.expected)
        elif assertion.check == "visible":
            actual = loc.first.is_visible(); passed = actual == (str(assertion.expected).lower() in {"true", "1"})
        elif assertion.check == "attribute":
            actual = loc.first.get_attribute(assertion.attribute, timeout=2500); passed = actual == str(assertion.expected)
        else:
            actual = loc.first.inner_text(timeout=2500)
            if assertion.check == "text":
                passed = str(assertion.expected) in actual
            else:
                numeric = re.search(r"-?\d+(?:\.\d+)?", actual.replace(",", ""))
                actual = float(numeric.group()) if numeric else None
                passed = actual is not None and (actual >= float(assertion.expected) if assertion.check == "number_min" else actual <= float(assertion.expected))
    except Exception as error:
        actual = f"Assertion could not be read: {type(error).__name__}"
        passed = False
    return CheckResult(name=assertion.name, category=assertion.category, passed=passed, expected=assertion.expected,
                       actual=actual, evidence=screenshot, severity=assertion.severity).model_dump()


def launch_browser(playwright):
    executable = os.getenv("GAMELAB_CHROMIUM")
    if not executable:
        if platform.system() == "Darwin":
            chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
            executable = str(chrome) if chrome.is_file() else None
        elif platform.system() == "Linux":
            executable = shutil.which("google-chrome") or shutil.which("google-chrome-stable")
    return playwright.chromium.launch(headless=True, chromium_sandbox=True,
                                     executable_path=executable or None,
                                     args=["--disable-background-networking", "--disable-component-update", "--disable-sync"])


def run_campaign(spec: CampaignSpec, output_root: Path, allowed_origins: set[str], run_id=None, trusted_first_party=False):
    if trusted_first_party is not True:
        raise ValueError("Customer builds require a dedicated isolated worker VM; host execution is disabled")
    origin = validate_target(spec.url, allowed_origins)
    run_id = run_id or secrets.token_hex(12)
    if not re.fullmatch(r"[a-f0-9]{24}", run_id):
        raise ValueError("Invalid run ID")
    output_root = output_root.resolve(); run_dir = output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False, mode=0o700)
    start = time.monotonic()
    env = {"os": platform.system(), "architecture": platform.machine(), "python": platform.python_version(),
           "playwright": version("playwright"), "viewport": [spec.width, spec.height], "touch": spec.persona.value == "mobile",
           "execution_mode": "trusted_first_party_host", "browser_sandbox": True}
    result = {"id": run_id, "started": now(), "spec": spec.model_dump(mode="json"), "environment": env,
              "attempts": [], "findings": [], "status": "running", "model_calls": [],
              "limitations": ["Bounded browser exploration, not a full-game completion guarantee.",
                              "Seeded action selection and Math.random; physics, GPU and wall-clock scheduling are not deterministic.",
                              "No physical-device, native-platform, audio, multiplayer, leak or entertainment validation implied."]}
    reasoner = None
    if spec.strategy == "multimodal":
        model_id = os.getenv("GAMELAB_REASONING_MODEL", "nvidia/Qwen3.8-27B-NVFP4")
        commercial_model(model_id)
        reasoner = LocalModel(model=model_id)
    with sync_playwright() as pw:
        browser = launch_browser(pw)
        env["browser"] = browser.version
        try:
            for repeat in range(spec.repeats):
                prefix = f"attempt-{repeat + 1}"
                attempt_dir = run_dir / prefix; attempt_dir.mkdir()
                attempt = {"number": repeat + 1, "actions": [], "checks": [], "errors": [], "logs": [],
                           "observations": [], "blocked_requests": [], "agent_failures": [], "state_hashes": []}
                context = browser.new_context(viewport={"width": spec.width, "height": spec.height},
                                              has_touch=spec.persona.value == "mobile", accept_downloads=False,
                                              service_workers="block", record_video_dir=str(attempt_dir),
                                              record_video_size={"width": min(spec.width, 1280), "height": min(spec.height, 800)})
                # Restrict all HTTP requests, including redirects, to the exact approved loopback origin.
                def route_request(route):
                    p = urlsplit(route.request.url)
                    if p.scheme in {"data", "blob"} or f"{p.scheme}://{p.netloc}" == origin:
                        route.continue_()
                    else:
                        if len(attempt["blocked_requests"]) < 50:
                            attempt["blocked_requests"].append({"origin": f"{p.scheme}://{p.netloc}", "method": route.request.method})
                        route.abort()
                context.route("**/*", route_request)
                # WebSockets require explicit blocking too; route_web_socket arrived after Playwright 1.49.
                if hasattr(context, "route_web_socket"):
                    context.route_web_socket("**/*", lambda ws: ws.close())
                else:
                    raise RuntimeError("This worker needs a Playwright release with WebSocket routing")
                context.add_init_script(f"""(()=>{{let s={spec.seed};Math.random=()=>{{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296}};
                window.__gamelabFrames=[];let last=0;function frame(t){{if(last&&window.__gamelabFrames.length<20000)window.__gamelabFrames.push(t-last);last=t;requestAnimationFrame(frame)}}requestAnimationFrame(frame);
                window.WebSocket=class{{constructor(){{throw new Error('GameLab network policy: WebSocket blocked')}}}};
                window.RTCPeerConnection=undefined;window.open=()=>null;}})();""")
                context.tracing.start(screenshots=False, snapshots=False, sources=False)
                page = context.new_page(); page.set_default_timeout(3000)
                page.on("pageerror", lambda error: attempt["errors"].append(str(error)[:2000]) if len(attempt["errors"]) < 100 else None)
                page.on("console", lambda msg: attempt["logs"].append({"type": msg.type, "text": msg.text[:1000]}) if len(attempt["logs"]) < 200 else None)
                page.on("dialog", lambda dialog: dialog.dismiss())
                final_image = f"{prefix}/final.png"
                planner_pool = ThreadPoolExecutor(max_workers=1) if reasoner else None
                pending_plan = None
                requested_step = None
                def collect_plan(future, applied):
                    try:
                        plan = future.result(timeout=reasoner.timeout + 1)
                        proposed = plan.pop("action")
                        plan.update(action_applied=applied, requested_step=requested_step)
                        result["model_calls"].append(plan)
                        for hypothesis in plan["hypotheses"]:
                            attempt["observations"].append({"type": "model_hypothesis", "text": str(hypothesis)[:2000]})
                        return proposed
                    except Exception as error:
                        attempt["agent_failures"].append({"step": requested_step, "type": type(error).__name__, "detail": str(error)[:300]})
                        return None
                try:
                    response = page.goto(spec.url, wait_until="domcontentloaded", timeout=spec.load_timeout_ms)
                    attempt["http_status"] = response.status if response else None
                    if spec.ready_selector:
                        page.locator(spec.ready_selector).first.wait_for(state="visible", timeout=spec.load_timeout_ms)
                    page.wait_for_timeout(spec.wait_ms)
                    page.screenshot(path=str(attempt_dir / "initial.png"), timeout=10000)
                    for action in spec.setup:
                        perform(page, action)
                        attempt["actions"].append({"phase": "setup", "action": action.model_dump(), "at_seconds": time.monotonic() - start})
                    agent = FastAgent(spec)
                    agent.visited.update(action.selector for action in spec.setup if action.kind == "click")
                    for step in range(spec.steps):
                        observation = page.evaluate(OBSERVER)
                        attempt["state_hashes"].append(digest({"text": observation["text"], "buttons": observation["buttons"]}))
                        action = agent.next_action(observation, step)
                        if pending_plan and pending_plan.done():
                            proposed = collect_plan(pending_plan, True)
                            if proposed:
                                action = proposed
                            pending_plan = None
                        if reasoner and pending_plan is None and step % spec.strategic_interval == 0:
                            # Never send frame-timing arrays or whole histories into the VLM prompt.
                            screen = {k: observation[k] for k in ["title", "text", "buttons", "canvas"]}
                            screen["text"] = screen["text"][:2000]
                            screen["buttons"] = screen["buttons"][:20]
                            requested_step = step
                            pending_plan = planner_pool.submit(reasoner.plan, {"game": spec.game, "persona": spec.persona.value, "screen": screen}, page.screenshot())
                        try:
                            perform(page, action)
                            attempt["actions"].append({"step": step, "action": action.model_dump(), "at_seconds": time.monotonic() - start})
                        except Exception as error:
                            attempt["agent_failures"].append({"step": step, "type": type(error).__name__, "detail": str(error)[:200]})
                        page.wait_for_timeout(spec.wait_ms)
                        if step % 10 == 0:
                            page.screenshot(path=str(attempt_dir / f"step-{step:03d}.png"), timeout=10000)
                    page.screenshot(path=str(attempt_dir / "final.png"), timeout=10000)
                    observation = page.evaluate(OBSERVER)
                    attempt["final_observation"] = observation
                    if observation["scrollWidth"] > spec.width + 2:
                        attempt["observations"].append({"type": "horizontal_overflow", "pixels": observation["scrollWidth"] - spec.width})
                    frames = observation["frames"]; frames.sort()
                    attempt["performance"] = {"raf_samples": len(frames), "p95_frame_ms": frames[min(len(frames)-1, int(len(frames)*.95))] if frames else None,
                                              "heap_bytes": observation["heap"], "scope": "browser requestAnimationFrame, not GPU frame time"}
                    for assertion in spec.assertions:
                        attempt["checks"].append(check_assertion(page, assertion, final_image))
                    attempt["checks"].append(CheckResult(name="No uncaught JavaScript exceptions", category="stability", passed=not attempt["errors"],
                                                         expected=0, actual=len(attempt["errors"]), evidence=final_image, severity="high").model_dump())
                    attempt["checks"].append(CheckResult(name="Game document loaded successfully", category="stability", passed=response is not None and response.ok,
                                                         expected="HTTP 2xx", actual=attempt["http_status"], evidence=final_image, severity="high").model_dump())
                except Exception as error:
                    attempt["harness_error"] = {"type": type(error).__name__, "detail": str(error)[:2000]}
                    # Navigation and automation failures alone are not confirmed game bugs.
                    try:
                        page.screenshot(path=str(attempt_dir / "final.png"), timeout=3000)
                    except Exception:
                        pass
                finally:
                    if pending_plan:
                        # Late responses are retained as not applied; fast input never waits for strategic inference.
                        collect_plan(pending_plan, False)
                    if planner_pool:
                        planner_pool.shutdown(wait=False, cancel_futures=True)
                    try:
                        context.tracing.stop(path=str(attempt_dir / "trace.zip"))
                    finally:
                        context.close()
                attempt["video"] = next((str(p.relative_to(run_dir)) for p in attempt_dir.glob("*.webm")), None)
                (attempt_dir / "inputs.json").write_text(json.dumps(attempt["actions"], indent=2))
                (attempt_dir / "logs.json").write_text(json.dumps({"errors": attempt["errors"], "console": attempt["logs"]}, indent=2))
                result["attempts"].append(attempt)
                (run_dir / "progress.json").write_text(json.dumps({"completed_attempts": len(result["attempts"]), "total": spec.repeats}))
        finally:
            browser.close()
    result["findings"] = findings_from_attempts(spec, result["attempts"], env)
    harness_failures = any(a.get("harness_error") for a in result["attempts"])
    model_failures = any(a["agent_failures"] for a in result["attempts"])
    result["status"] = "incomplete" if harness_failures else "degraded" if model_failures else "completed"
    result["scores"] = score_run(result["attempts"], result["findings"], spec.required_categories, spec.release_threshold)
    if harness_failures or model_failures:
        result["scores"]["release_readiness"]["status"] = "incomplete_execution"
    if spec.baseline_run:
        baseline = output_root / spec.baseline_run / "attempt-1/final.png"
        current = run_dir / "attempt-1/final.png"
        if baseline.is_file() and current.is_file():
            result["visual_regression"] = compare_images(baseline, current)
    result["gameplay_metrics"] = gameplay_metrics(result["attempts"])
    result["finished"] = now()
    storage = sum(p.stat().st_size for p in run_dir.rglob("*") if p.is_file())
    result["usage"] = {"wall_seconds": round(time.monotonic() - start, 3), "evidence_bytes": storage,
                       "model_calls": len(result["model_calls"]), "gpu_seconds": None, "gpu_memory_bytes": None,
                       "cost_usd": None, "cost_status": "rates_and_gpu_telemetry_not_configured"}
    write_report(run_dir, result)
    return result


def findings_from_attempts(spec, attempts, env):
    failed = defaultdict(list)
    for attempt in attempts:
        seen = set()
        for check in attempt["checks"]:
            key = (check["name"], check["category"])
            if not check["passed"] and key not in seen:
                failed[key].append(check)
                seen.add(key)
    findings = []
    for (name, category), checks in failed.items():
        count = len(checks)
        confirmed = count >= 2
        fingerprint = digest({"game": spec.game, "name": name, "category": category})
        details = ["Open " + spec.url, f"Use {spec.persona.value} persona, seed {spec.seed}, viewport {spec.width}×{spec.height}",
                   "Replay the recorded setup and gameplay actions in attempt-1/inputs.json", "Evaluate assertion: " + name]
        findings.append(Finding(id="GL-" + fingerprint[:12].upper(), fingerprint=fingerprint, title=name,
            status="confirmed" if confirmed else "observation", severity=checks[0]["severity"], priority="P1" if checks[0]["severity"] in {"high", "critical"} else "P2",
            game_version=spec.version, environment=env, evidence=sorted({c["evidence"] for c in checks}),
            reproduction_steps=details, expected_behavior=str(checks[0]["expected"]), actual_behavior=str([c["actual"] for c in checks]),
            reproduction_frequency={"reproduced": count, "attempted": spec.repeats},
            logs=[f"attempt-{i+1}/logs.json" for i in range(len(attempts))],
            suggested_root_cause="Not established. Inspect the assertion and attached logs; an invalid test oracle remains possible.",
            suggested_corrective_action="Review evidence and game requirements, reproduce independently, then add a targeted regression.",
            confidence=count / spec.repeats, category=category).model_dump())
    return findings


def write_report(run_dir, result):
    (run_dir / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    lines = [f"# 914 GameLab AI · {result['spec']['game']}", "", "Developed by [914 Labs](https://914labs.dev/)", "",
             f"Run: `{result['id']}` · Build: `{result['spec']['version']}` · Status: **{result['status']}**", "",
             f"Release gate: **{result['scores']['release_readiness']['status']}**", "",
             "## Evidence and findings", ""]
    for finding in result["findings"]:
        lines += [f"### {finding['id']} · {finding['title']}", "", f"{finding['status']} · {finding['severity']} · {finding['reproduction_frequency']}", "",
                  f"Expected: {finding['expected_behavior']}", f"Actual: {finding['actual_behavior']}", ""]
        lines += [f"- {step}" for step in finding["reproduction_steps"]] + [""]
        lines += [f"[Screenshot]({path})" for path in finding["evidence"]] + [""]
    if not result["findings"]:
        lines += ["No reproducible assertion failures in the executed checks. This does not establish absence of defects.", ""]
    lines += ["## Scores", "", "| Category | Score | Executed checks |", "|---|---:|---:|"]
    for name, value in result["scores"]["categories"].items():
        lines += [f"| {name.replace('_',' ')} | {value['score'] if value['score'] is not None else 'Not evaluated'} | {value['assertions']} |"]
    lines += ["", result["scores"]["methodology"], "", "## Limits", ""] + ["- " + x for x in result["limitations"]]
    (run_dir / "report.md").write_text("\n".join(lines) + "\n")


def compare_runs(previous: dict, current: dict):
    old = {f["fingerprint"]: f for f in previous["findings"] if f["status"] == "confirmed"}
    new = {f["fingerprint"]: f for f in current["findings"] if f["status"] == "confirmed"}
    executed = {digest({"game": current["spec"]["game"], "name": c["name"], "category": c["category"]})
                for a in current["attempts"] for c in a["checks"]}
    return {"new": sorted(new.keys() - old.keys()), "recurring": sorted(new.keys() & old.keys()),
            "not_reproduced": sorted((old.keys() - new.keys()) & executed),
            "not_retested": sorted((old.keys() - new.keys()) - executed),
            "note": "Not reproduced is not a confirmed fix; compare equivalent builds, controls and coverage."}
