#!/usr/bin/env python3
"""Render saved, unreviewed cloud observations without changing their status."""
import html
import json
from pathlib import Path
from statistics import mean


def main():
    root = Path(__file__).resolve().parents[1]
    out = root / "outputs/crazy-tuktuk-vast/20261205-a100-evaluation"
    result = json.loads((out / "gamelab-eval/results-torch/evaluation.json").read_text())
    inputs = json.loads((out / "gamelab-eval/cases.json").read_text())["cases"]
    cases = result["cases"]
    assert [c["id"] for c in inputs] == [c["id"] for c in cases]
    esc = lambda value: html.escape(str(value), quote=True)
    valid = sum(c["valid_json_contract"] for c in cases)
    cards = []
    for number, (source, case) in enumerate(zip(inputs, cases), 1):
        parsed = case.get("parsed") or {}
        sections = []
        for key in ("suspected_issues", "visible_evidence", "uncertainty"):
            value = parsed.get(key)
            if value is None:
                continue
            body = ("<ul>" + "".join(f"<li>{esc(v)}</li>" for v in value) + "</ul>"
                    if isinstance(value, list) else f"<p>{esc(value)}</p>")
            sections.append(f"<h3>{esc(key.replace('_', ' ').title())}</h3>{body}")
        image = "../20261205-eval-ready/" + source["image"]
        status = "Valid JSON · unreviewed" if case["valid_json_contract"] else "Invalid JSON · truncated response · unreviewed"
        cards.append(f'''<article><h2>{number:02d} · {esc(Path(source['image']).stem)}</h2>
<p class="badge">{esc(status)} · {case['latency_seconds']:.2f} seconds</p>
<img src="{esc(image)}" alt="Native Crazy TukTuk capture {number}">
<details><summary>Input context</summary><p>{esc(source['prompt'])}</p></details>
{''.join(sections)}<details><summary>Raw model response</summary><pre>{esc(case['response'])}</pre></details>
<p class="small">Case {esc(case['id'])}. Human reviewed: false. Training eligible: false.</p></article>''')
    peak = max(c["peak_torch_allocated_bytes"] for c in cases) / 1024**3
    content = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Crazy TukTuk · Vast evaluation</title><style>
body{{margin:0;background:#101723;color:#e7edf6;font:16px/1.6 system-ui,sans-serif}}main{{max-width:1100px;margin:auto;padding:32px 24px}}h1{{font-size:36px;line-height:1.2}}h2{{font-size:22px;overflow-wrap:anywhere}}h3{{font-size:16px;margin-bottom:4px}}a{{color:#8bd7ff}}article,.notice,.metrics{{padding:24px;margin:22px 0;border:1px solid #34465e;border-radius:14px;background:#192436}}img{{display:block;width:100%;height:auto;border-radius:8px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}}.notice{{border-left:5px solid #ffc36b}}.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:16px}}.metrics strong{{font-size:26px;display:block}}.small,.badge{{font-size:13px;color:#bdcce0}}summary{{cursor:pointer;color:#8bd7ff}}footer{{margin-top:36px}}code{{overflow-wrap:anywhere}}
</style><main><p class="badge">914 LABS · MEASURED CLOUD BASELINE · 5 DECEMBER 2026</p>
<h1>Crazy TukTuk visual evaluation</h1><p>Qwen3.5-9B ran on a rented NVIDIA A100 80 GB through Vast.ai. The model inspected saved native screenshots; this was not a live gameplay agent.</p>
<div class="notice"><strong>Unreviewed observations, no training.</strong> These outputs are hypotheses, not confirmed bugs or approved labels. Detection accuracy, recall and false-positive rate are unmeasured. No checkpoint was fine-tuned.</div>
<div class="metrics"><div><strong>{len(cases)}</strong>screenshots evaluated</div><div><strong>{valid}/{len(cases)}</strong>valid JSON responses</div><div><strong>{result['wall_seconds']:.1f}s</strong>successful run wall time</div><div><strong>{mean(c['latency_seconds'] for c in cases):.2f}s</strong>mean image latency</div><div><strong>{peak:.2f} GiB</strong>peak Torch allocation</div></div>
<h2>What the baseline tells us</h2><p>The cloud inference pipeline works. Model judgment still needs calibration and reviewed examples: it treats 131 km/h as a likely physics bug despite Crazy TukTuk's arcade design. One truncated response confuses the Bangui setting with French “banque” and is invalid JSON. Neither claim establishes a game defect. The large red recovery wall is an intentional test obstacle.</p>
<p>All 18 outputs and their input IDs were preserved. The results archive and all eight files in its manifest were checksum-verified after download. The initial loader failure is retained separately: an optional optimized kernel was incompatible with the vendor Torch build; the successful retry disabled Hub kernels and used PyTorch CUDA with SDPA.</p>
<p><a href="gamelab-eval/results-torch/evaluation.json">Successful raw results</a> · <a href="gamelab-results-manifest.json">Download manifest</a> · <a href="../../crazy-tuktuk-native/20261205-baseline-02/report.html">Native gameplay benchmark</a></p>
<details><summary>Reproduction environment</summary><pre>{esc(json.dumps({'model':result['model'],'revision':result['revision'],'environment':result['environment']},indent=2))}</pre></details>
{''.join(cards)}<footer>Developed by <a href="https://914labs.dev/">914 Labs</a></footer></main></html>'''
    (out / "report.html").write_text(content)
    print(out / "report.html")


if __name__ == "__main__":
    main()
