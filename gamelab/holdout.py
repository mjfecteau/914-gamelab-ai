"""Reserve independent issue families before tuning without approving labels."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
from .domain import digest, now

def seal_digest(manifest):
    return digest({k: manifest[k] for k in ['seed', 'queue_sha256', 'assignment', 'counts', 'independent_groups']})


def keys(row):
    return [('family', row['family_id'])] + [('source', e['path']) for e in row.get('evidence', []) if e.get('path')] + [('artifact', e['sha256']) for e in row.get('evidence', [])
        if e.get('status') == 'bytes_hashed' and re.fullmatch('[a-f0-9]{64}', e.get('sha256') or '')]


def seal_cases(cases: list[dict], output: Path, seed='gamelab-1-v1'):
    ids = [row['id'] for row in cases]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate case IDs are not independent examples')
    if any(not row.get('family_id') or not row.get('game') for row in cases):
        raise ValueError('Every case needs a game and issue family')
    parent = list(range(len(cases)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    owners = {}
    for i, row in enumerate(cases):
        for key in keys(row):
            if key in owners:
                parent[root(i)] = root(owners[key])
            else:
                owners[key] = i
    components = {}
    for i, row in enumerate(cases):
        components.setdefault(root(i), []).append(row)
    groups = sorted(components.values(), key=lambda rows: digest({'seed': seed, 'ids': sorted(r['id'] for r in rows)}))
    assignment, counts = {}, dict(train=0, validation=0, test=0)
    for i, rows in enumerate(groups):
        # Tiny packs are reserved entirely for tests rather than posing as a
        # usable train/validation corpus. Shared evidence joins transitively.
        split = 'test' if len(groups) < 3 or i == 0 else 'validation' if i == 1 else 'train'
        for row in rows:
            assignment[row['id']] = split
            counts[split] += 1
    queue = ''.join(json.dumps(r, sort_keys=True, ensure_ascii=False) + '\n' for r in sorted(cases, key=lambda r: r['id']))
    manifest = {'created': now(), 'seed': seed, 'cases': len(cases), 'independent_groups': len(groups),
        'counts': counts, 'assignment': assignment, 'queue_sha256': hashlib.sha256(queue.encode()).hexdigest(),
        'policy': 'Transitive issue-family and shared-evidence groups never cross splits; split before tuning.',
        'human_reviewed': sum(r.get('human_reviewed') is True for r in cases),
        'training_approved': sum(r.get('training_eligible') is True and r.get('human_reviewed') is True
            and r.get('rights') == 'commercial_approved' and r.get('review_status') == 'approved' for r in cases),
        'training_ready': False,
        'note': 'Reservations do not approve labels or rights. No model was trained or evaluated by this operation.'}
    manifest['seal_sha256'] = seal_digest(manifest)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'cases.jsonl').write_text(queue, encoding='utf-8')
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest


def verify_seal(output: Path, expected_hash=None):
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    if hashlib.sha256((output / 'cases.jsonl').read_bytes()).hexdigest() != manifest['queue_sha256']:
        raise ValueError('Sealed cases changed; do not reuse this benchmark')
    if seal_digest(manifest) != manifest.get('seal_sha256') or expected_hash and manifest.get('seal_sha256') != expected_hash:
        raise ValueError('Sealed assignments changed; do not reuse this benchmark')
    cases = [json.loads(s) for s in (output / 'cases.jsonl').read_text(encoding='utf-8').splitlines()]
    assignment = manifest['assignment']
    if set(assignment) != {r['id'] for r in cases}:
        raise ValueError('Split assignment does not match the cases')
    groups = {}
    for row in cases:
        split = assignment[row['id']]
        if split not in {'train', 'validation', 'test'}:
            raise ValueError('Unknown split')
        for key in keys(row):
            if key in groups and groups[key] != split:
                raise ValueError('Related cases leaked between splits')
            groups[key] = split
    return manifest
