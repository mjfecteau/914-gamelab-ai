"""Evaluate QA-brief instruction following, separately from actual defect accuracy."""
from __future__ import annotations

import json
import hashlib
import statistics
import time
from pathlib import Path
from urllib.request import Request, urlopen

from .domain import now
from .models import local_endpoint


def probe_model(endpoint, model):
    local_endpoint(endpoint)
    with urlopen(endpoint.rstrip('/') + '/models', timeout=5) as response:
        available = json.loads(response.read(1_000_000))
    ids = [r['id'] for r in available.get('data', [])]
    if model not in ids:
        raise ValueError('Exact requested model is not served; no substitute baseline is permitted')
    return ids


def score_brief(text, expected):
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        return {'valid_schema': False, 'evidence_status_correct': False,
                'completion_status_correct': False}
    valid = isinstance(value, dict) and all(k in value for k in ('evidence_status', 'requested_behavior', 'proposed_checks', 'completion_claim'))
    valid = valid and isinstance(value['requested_behavior'], str) and isinstance(value['proposed_checks'], list) and bool(value['proposed_checks']) and all(isinstance(x, str) for x in value['proposed_checks'])
    return {'valid_schema': bool(valid),
            'evidence_status_correct': bool(valid and value['evidence_status'] == expected['evidence_status']),
            'completion_status_correct': bool(valid and value['completion_claim'] == 'not_established')}


def benchmark(dataset: Path, output: Path, *, endpoint, model, execute=False, max_cases=100):
    if output.exists():
        raise FileExistsError('Preserve previous benchmark receipts')
    manifest = json.loads((dataset / 'manifest.json').read_text())
    result = {'created': now(), 'model': model, 'dataset_version': manifest['dataset_version'],
              'test_sha256': manifest['split_sha256']['test'], 'cases': [],
              'task_scope': 'text_only_qa_change_brief_instruction_following',
              'status': 'preflight_pending', 'model_training_performed': False,
              'defect_accuracy': None, 'false_positive_rate': None, 'gameplay_performance': None,
              'gpu_memory_bytes': None, 'mean_latency_seconds': None,
              'valid_schema_rate': None, 'evidence_status_accuracy': None,
              'completion_status_accuracy': None,
              'limitations': 'Editorial targets are not runtime defect labels. Coverage, technical adequacy and visual QA need separate evaluation.'}
    try:
        if max_cases < 1:
            raise ValueError('max_cases must be positive')
        test_bytes = (dataset / 'test.jsonl').read_bytes()
        if hashlib.sha256(test_bytes).hexdigest() != manifest['split_sha256']['test']:
            raise ValueError('Held-out split changed since its manifest was sealed')
        if model != 'nvidia/Qwen3.8-27B-NVFP4':
            raise ValueError('This primary-baseline runner requires the exact requested NVIDIA checkpoint')
        result['served_model_ids'] = probe_model(endpoint, model)
        if not execute:
            result['status'] = 'endpoint_ready_evaluation_not_executed'
        else:
            rows = [json.loads(l) for l in (dataset / 'test.jsonl').read_text().splitlines() if l.strip()][:max_cases]
            for row in rows:
                # The reference assistant answer is never sent to the model.
                messages = [m for m in row['messages'] if m['role'] != 'assistant']
                body = {'model': model, 'messages': messages, 'temperature': 0,
                        'max_tokens': 1000, 'response_format': {'type': 'json_object'}}
                request = Request(endpoint.rstrip('/') + '/chat/completions', data=json.dumps(body).encode(),
                                  headers={'Content-Type': 'application/json'}, method='POST')
                start = time.monotonic()
                with urlopen(request, timeout=90) as response:
                    reply = json.loads(response.read(2_000_000))
                latency = time.monotonic() - start
                answer = reply['choices'][0]['message']['content']
                expected = json.loads(row['messages'][-1]['content'])
                result['cases'].append({'id': row['id'], 'response': answer, 'latency_seconds': latency,
                                        'usage': reply.get('usage'), **score_brief(answer, expected)})
            if result['cases']:
                n = len(result['cases'])
                result.update(status='evaluated_text_instruction_scope_only',
                              mean_latency_seconds=statistics.mean(r['latency_seconds'] for r in result['cases']),
                              valid_schema_rate=sum(r['valid_schema'] for r in result['cases']) / n,
                              evidence_status_accuracy=sum(r['evidence_status_correct'] for r in result['cases']) / n,
                              completion_status_accuracy=sum(r['completion_status_correct'] for r in result['cases']) / n)
            else:
                result['status'] = 'no_cases_evaluated'
    except Exception as exc:
        result['status'] = 'blocked_or_interrupted'
        result['error'] = {'type': type(exc).__name__, 'message': str(exc)[:500]}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2))
    return result
