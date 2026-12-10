"""Validate grounding, split isolation and privacy of the text QA-brief draft."""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamelab.pilot_dataset import normalize, safe_text

p = argparse.ArgumentParser()
p.add_argument('--dataset', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
if a.output.exists(): raise SystemExit('Preserve existing quality receipts')
m = json.loads((a.dataset / 'manifest.json').read_text())
sources = {}
for path, checksum in m['source_pack_sha256'].items():
    source = Path(path)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == checksum, 'Source pack changed'
    if source.name in ('user-correction-candidates.jsonl', 'request-candidates.jsonl'):
        sources.update({r['id']:r for r in map(json.loads, source.read_text().splitlines())})
ids, projects, counts, parents = set(), {}, {}, {}
for split in ('train', 'validation', 'test'):
    path = a.dataset / (split + '.jsonl')
    assert hashlib.sha256(path.read_bytes()).hexdigest() == m['split_sha256'][split]
    rows = [json.loads(l) for l in path.read_text().splitlines()]
    counts[split] = len(rows); projects[split] = set(); parent_count = Counter()
    for row in rows:
        assert row['id'] not in ids; ids.add(row['id'])
        source = sources[row['source_id']]
        assert not source.get('payload_removed')
        raw = normalize(source['request'])
        assert row['source_quote'] in raw, 'Requirement is not an extractive source span'
        assert hashlib.sha256(row['source_quote'].encode()).hexdigest() == row['source_requirement_sha256']
        assert hashlib.sha256(raw.encode()).hexdigest() == row['source_request_sha256']
        prompt = json.loads(row['messages'][1]['content'])
        target = json.loads(row['messages'][-1]['content'])
        assert prompt['historical_request'] == target['requested_behavior'] == safe_text(row['source_quote'])
        assert target['completion_claim'] == 'not_established' and not row['runtime_fix_verified']
        assert len(target['proposed_checks']) >= 2
        visible = json.dumps(row['messages'])
        assert not re.search(r'/Users/|/home/|ghp_[A-Za-z0-9]|hf_[A-Za-z0-9]{20}|sk-[A-Za-z0-9]{16}', visible)
        projects[split].add(row['project']); parent_count[row['source_id']] += 1
    assert max(parent_count.values(), default=0) <= m['maximum_examples_per_source_request']
    parents[split] = len(parent_count)
assert not (projects['train'] & projects['test'] or projects['train'] & projects['validation'] or projects['test'] & projects['validation'])
assert counts == m['counts']
receipt = {'status':'passed_structural_grounding_and_privacy_checks', 'counts':counts,
           'source_parent_counts':parents, 'requirements_are_source_spans':True,
           'whole_project_splits_disjoint':True, 'runtime_defect_labels_verified':False,
           'semantic_target_review':'Policy-assisted editorial guidance; independent target-quality and baseline review still required.',
           'training_ready':False, 'model_training_performed':False}
a.output.parent.mkdir(parents=True, exist_ok=True);a.output.write_text(json.dumps(receipt, indent=2));print(json.dumps(receipt, indent=2))
