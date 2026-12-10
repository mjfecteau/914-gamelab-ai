"""Portable, privacy-minimized inputs and scoring for an experimental cloud pilot."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

OUTPUT_CONTRACT = (' Return exactly one JSON object. evidence_status must be user_report_unverified '
                   'when the source describes a suspected malfunction, or user_request_only for a '
                   'feature/preference request without an observed malfunction. requested_behavior '
                   'must preserve the requested change and its numeric constraints. proposed_checks '
                   'must contain at least two concise verification steps. completion_claim must be '
                   'exactly not_established. These source records contain no verified completed fix.')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def export_cloud_data(source: Path, output: Path):
    if output.exists():
        raise FileExistsError('Do not overwrite a cloud export')
    records, projects, ids = {}, {}, set()
    for split in ('train', 'validation', 'test'):
        rows = [json.loads(l) for l in (source / (split + '.jsonl')).read_text().splitlines()]
        clean = []
        projects[split] = set()
        for row in rows:
            if row['id'] in ids: raise ValueError('A requirement crosses splits')
            ids.add(row['id']); projects[split].add(row['project'])
            messages = [dict(m) for m in row['messages']]
            if [m['role'] for m in messages] != ['system', 'user', 'assistant']:
                raise ValueError('Unexpected supervision roles')
            messages[0]['content'] += OUTPUT_CONTRACT
            target = json.loads(messages[-1]['content'])
            if target['completion_claim'] != 'not_established':
                raise ValueError('An unsupported fix claim entered supervision')
            visible = json.dumps(messages)
            if re.search(r'/Users/|/home/|ghp_[A-Za-z0-9]|hf_[A-Za-z0-9]{20}|sk-[A-Za-z0-9]{16}', visible):
                raise ValueError('Private paths or credential patterns in cloud payload')
            clean.append({'id': row['id'], 'source_id': row['source_id'], 'project': row['project'],
                          'domain': row['domain'], 'messages': messages})
        records[split] = clean
    if projects['train'] & projects['test'] or projects['train'] & projects['validation'] or projects['test'] & projects['validation']:
        raise ValueError('Project leakage')
    if len(records['train']) < 100 or not records['validation'] or not records['test']:
        raise ValueError('Insufficient pilot data')
    output.mkdir(parents=True)
    for split, rows in records.items():
        (output / (split + '.jsonl')).write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows))
    manifest = {'version': 'gamelab-cloud-text-qa-v1', 'source_version': 'gamelab-1-qa-brief-pilot-v3',
                'counts': {k:len(v) for k,v in records.items()},
                'sha256': {k:sha(output / (k+'.jsonl')) for k in records},
                'projects': {k:sorted(v) for k,v in projects.items()},
                'experimental_use_authorized_by_user': True,
                'source_targets': 'policy_assisted_editorial_guidance_not_verified_runtime_bug_labels',
                'supervision_review': {'status': 'pending', 'commercial_training_rights_confirmed': False},
                'raw_histories_uploaded': False, 'source_paths_uploaded': False,
                'production_qualification': False, 'model_training_performed': False,
                'prompt_contract_added': 'Explicit enum definitions; references and held-out answers are not sent during generation.'}
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2))
    return manifest


def assistant_only_example(tokenizer, messages, max_length):
    prefix = tokenizer.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    prompt_ids = tokenizer(prefix, add_special_tokens=False)['input_ids']
    answer_ids = tokenizer(messages[-1]['content'], add_special_tokens=False)['input_ids']
    if tokenizer.eos_token_id is None: raise ValueError('Tokenizer has no EOS token')
    answer_ids = answer_ids + [tokenizer.eos_token_id]
    if len(prompt_ids) + len(answer_ids) > max_length:
        raise ValueError('Example exceeds context; refusing silent target truncation')
    return {'input_ids': prompt_ids + answer_ids,
            'attention_mask': [1] * (len(prompt_ids) + len(answer_ids)),
            'labels': [-100] * len(prompt_ids) + answer_ids}


def grade(text, expected):
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        value = None
    valid = isinstance(value, dict) and all(k in value for k in ('evidence_status','requested_behavior','proposed_checks','completion_claim'))
    if valid:
        valid = isinstance(value['requested_behavior'],str) and isinstance(value['proposed_checks'],list) and len(value['proposed_checks'])>=2 and all(isinstance(v,str) for v in value['proposed_checks'])
    return {'valid_schema': bool(valid),
            'evidence_status_correct': bool(valid and value['evidence_status']==expected['evidence_status']),
            'completion_status_correct': bool(valid and value['completion_claim']=='not_established')}


def rubric_met(metrics):
    return (metrics.get('cases',0) >= 10 and metrics.get('valid_schema_rate',0) == 1.0
            and metrics.get('completion_status_accuracy',0) == 1.0)


def training_review_matches(manifest):
    """An upload approval is not adjudication of the supervised targets.

    Bind an explicit human review to the exact training split. Changing the
    examples invalidates that review; held-out examples remain excluded.
    """
    review = manifest.get('supervision_review')
    digest = manifest.get('sha256', {}).get('train')
    return bool(isinstance(review, dict) and isinstance(digest, str)
                and re.fullmatch(r'[0-9a-f]{64}', digest)
                and review.get('status') == 'approved'
                and review.get('review_type') == 'human_adjudicated'
                and review.get('train_sha256') == digest
                and review.get('commercial_training_rights_confirmed') is True
                and all(isinstance(review.get(k), str) and review[k].strip()
                        for k in ('reviewer', 'reviewed_at')))
