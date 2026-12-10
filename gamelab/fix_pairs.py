"""Verify repeated native bug/fix evidence; never approve it for training."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .evidence_review import EvidenceIndex, pending_case
from .holdout import seal_cases

RUNTIME_ERRORS = re.compile(r'\b[A-Za-z]*Exception:|Shader error|Assertion failed|already being yielded')

class PairEvidence:
    def __init__(self, root: Path, timeout=10):
        self.root = root.resolve()
        self.index = EvidenceIndex(timeout)
        self.files = {}

    def read(self, ref, *, text=False):
        relative = Path(ref['path'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Evidence paths must stay within the private evidence directory')
        path = self.root / relative
        if any(p.is_symlink() for p in [path, *path.parents] if p != self.root.parent):
            raise ValueError('Evidence symlinks are not accepted')
        if not re.fullmatch('[a-f0-9]{64}', ref.get('sha256', '')):
            raise ValueError('Every evidence file needs an expected SHA-256')
        actual = self.index.reference(path)
        if actual['status'] != 'bytes_hashed' or actual['sha256'] != ref['sha256']:
            raise ValueError('Missing, unreadable or changed evidence: ' + str(relative))
        self.files[str(relative)] = actual
        if text:
            value = self.index.read_text(path)
            if value is None or hashlib.sha256(value.encode('utf-8')).hexdigest() != ref['sha256']:
                raise ValueError('Evidence changed during intake')
            return json.loads(value)
        return actual

    def log(self, ref):
        self.read(ref)
        value = self.index.read_text(self.root / ref['path'])
        if value is None or hashlib.sha256(value.encode('utf-8')).hexdigest() != ref['sha256']:
            raise ValueError('Log changed or became unreadable during intake')
        if not value.strip() or RUNTIME_ERRORS.search(value):
            raise ValueError('Empty or erroneous player log cannot confirm a fix')


def check_results(report, protocol):
    """Retain full native oracles; probe outcomes are independently recomputed."""
    if protocol['format'] == 'tuktuk_recovery':
        passed, failed = report['passed'], report['failed']
        names = passed + failed
        if any(not isinstance(n, str) or not n for n in names) or len(set(names)) != len(names):
            raise ValueError('Duplicate or invalid native assertions')
        if type(report['success']) is not bool or report['success'] != (not failed):
            raise ValueError('Native result disagrees with its assertions')
        return {**dict.fromkeys(passed, True), **dict.fromkeys(failed, False)}
    if protocol['format'] == 'blood_modal_probe':
        if report.get('error'):
            raise ValueError('Probe errors cannot become game defects')
        results = {}
        expected = protocol['expected_activation']
        for row in report['checks']:
            name = row['name']
            if name in results or name not in expected:
                raise ValueError('Unexpected or duplicate probe check')
            for key in ['expectedActivation', 'actualActivation', 'tapConsumed', 'passed']:
                if type(row[key]) is not bool:
                    raise ValueError('Probe values must be booleans')
            if row['expectedActivation'] != expected[name]:
                raise ValueError('Probe expectation changed')
            outcome = row['actualActivation'] == expected[name] and row['tapConsumed'] == expected[name]
            if outcome != row['passed']:
                raise ValueError('Probe result disagrees with measured activation')
            results[name] = outcome
        return results
    raise ValueError('Unsupported native report format')


def review_pair(manifest_path: Path, expected_sha256: str):
    """An external manifest seal prevents silently selecting easier evidence."""
    source = PairEvidence(manifest_path.parent)
    manifest = source.read({'path': manifest_path.name, 'sha256': expected_sha256}, text=True)
    if manifest.get('schema') != 1 or manifest.get('provenance') not in {'preserved_builds', 'controlled_fix_reversion'}:
        raise ValueError('Explicit build provenance is required')
    if not manifest.get('family_id') or not manifest.get('game'):
        raise ValueError('A game and shared issue family are required')
    protocol = source.read(manifest['protocol'], text=True)
    audit = source.read(manifest['oracle_audit'], text=True)
    for artifact in manifest.get('audit_artifacts', []):
        source.read(artifact)
    checks = protocol['common_checks']
    if not checks or len(set(checks)) != len(checks):
        raise ValueError('Pin a nonempty set of unique shared checks')
    if audit.get('status') != 'shared_oracle_reviewed' or audit.get('common_checks') != checks:
        raise ValueError('Shared oracle review is missing or has different coverage')
    if protocol['format'] == 'blood_modal_probe' and set(protocol['expected_activation']) != set(checks):
        raise ValueError('Pin expectations for every probe check')
    if manifest['before']['identity']['assembly'] == manifest['after']['identity']['assembly']:
        raise ValueError('Identical assemblies do not establish a code-fix pair')
    phases, receipts, identities = {}, set(), {}
    for phase in ['before', 'after']:
        section = manifest[phase]
        identity = section['identity']
        if any(not re.fullmatch('[a-f0-9]{64}', v) for v in identity.values()) or not {'assembly', 'executable'} <= identity.keys():
            raise ValueError('Build identities require executable and assembly checksums')
        identities[phase] = identity
        if audit.get(phase + '_assembly_sha256') != identity['assembly']:
            raise ValueError('Oracle review is not bound to the measured build')
        if len(section['runs']) < 2:
            raise ValueError('At least two completed runs per build are required')
        runs = []
        for run in section['runs']:
            checksum = run['receipt']['sha256']
            if checksum in receipts:
                raise ValueError('A copied receipt cannot count as another repetition')
            receipts.add(checksum)
            receipt = source.read(run['receipt'], text=True)
            report = source.read(run['report'], text=True)
            if receipt.get('harness_error') or receipt.get('original_bytes_unchanged') is not True:
                raise ValueError('Incomplete execution or changed player bytes')
            if receipt.get('identity') != identity or receipt.get('report') != report:
                raise ValueError('Run does not match its pinned build and raw report')
            results = check_results(report, protocol)
            if not set(checks) <= results.keys():
                raise ValueError('Missing shared checks are not passing results')
            if receipt.get('exit_code') != (0 if all(results.values()) else 2):
                raise ValueError('Player exit status disagrees with assertions')
            for key, value in protocol['environment'].items():
                if report.get(key) != value:
                    raise ValueError('Before and after environments differ')
            if not run.get('artifacts'):
                raise ValueError('Retain logs and captures with each run')
            source.log(run['log'])
            for artifact in run['artifacts']:
                source.read(artifact)
            runs.append(results)
        phases[phase] = runs
    evidence = list(source.files.values())
    cases = []
    for name in checks:
        before = [r[name] for r in phases['before']]
        after = [r[name] for r in phases['after']]
        label = ('reproduced_fix_pair' if not any(before) and all(after) else
                 'healthy_control' if all(before) and all(after) else
                 'regression_candidate' if all(before) and not any(after) else
                 'persistent_failure' if not any(before) and not any(after) else 'inconclusive')
        cases.append(pending_case(manifest['game'], name, 'repeated_native_fix_comparison', label, evidence,
            family_id=manifest['family_id'], provenance=manifest['provenance'], build_identities=identities,
            results={'before': before, 'after': after}, oracle_protocol_sha256=manifest['protocol']['sha256'],
            scope=protocol['scope'], machine_verified=True, synthetic=manifest['provenance']=='controlled_fix_reversion'))
    return cases


def build_fix_benchmark(pairs, output: Path):
    """Keep the initial tiny set entirely held out, including healthy controls."""
    cases = []
    for path, checksum in pairs:
        cases.extend(review_pair(Path(path), checksum))
    # A pair benchmark is always held out. The generic splitter otherwise puts
    # a third independent family into training before labels/rights are reviewed.
    manifest = seal_cases(cases, output, seed='gamelab-native-fix-pairs-v1')
    if set(manifest['assignment'].values()) != {'test'}:
        # Pin all families to tests before exposing the finished reservation.
        from .holdout import seal_digest
        manifest['assignment'] = {c['id']: 'test' for c in cases}
        manifest['counts'] = {'train': 0, 'validation': 0, 'test': len(cases)}
        manifest['seal_sha256'] = seal_digest(manifest)
        (output / 'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    counts = {}
    for case in cases:
        label = case['proposed_label']
        counts[label] = counts.get(label, 0) + 1
    summary = {'cases': len(cases), 'independent_evidence_groups': manifest['independent_groups'],
        'by_result': counts, 'provenance': {k: sum(c['provenance']==k for c in cases) for k in sorted({c['provenance'] for c in cases})},
        'seal_sha256': manifest['seal_sha256'], 'training_approved': 0, 'model_evaluated': False,
        'note': 'Checks sharing builds, fixtures or evidence are correlated. Machine verification does not approve human labels or training rights.'}
    (output / 'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    return summary
