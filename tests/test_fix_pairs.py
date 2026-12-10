"""Synthetic fixtures test evidence validation, never game/model performance."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from gamelab.fix_pairs import build_fix_benchmark, check_results, review_pair
from gamelab.holdout import verify_seal


def write(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True)+'\n')
    return {'path': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def fixture(root, family='fixture', game='Synthetic fixture'):
    checks = ['seeded defect', 'healthy control']
    protocol = write(root, 'protocol.json', {'format': 'tuktuk_recovery', 'scope': 'Synthetic validator fixture',
        'common_checks': checks, 'environment': {'width': 1440, 'height': 900, 'gpu': 'synthetic'}})
    audit = write(root, 'audit.json', {'status': 'shared_oracle_reviewed', 'common_checks': checks,
        'before_assembly_sha256': 'a'*64, 'after_assembly_sha256': 'b'*64})
    manifest = {'schema': 1, 'game': game, 'family_id': family, 'provenance': 'preserved_builds',
        'protocol': protocol, 'oracle_audit': audit}
    for phase, h in [('before', 'a'), ('after', 'b')]:
        identity = {'assembly': h*64, 'executable': 'c'*64}
        runs = []
        for repeat in range(2):
            report = {'passed': ['healthy control'] if phase=='before' else checks,
                'failed': ['seeded defect'] if phase=='before' else [], 'success': phase=='after',
                'width': 1440, 'height': 900, 'gpu': 'synthetic'}
            prefix = f'{phase}-{repeat}'
            raw = write(root, prefix+'/report.json', report)
            receipt = write(root, prefix+'/receipt.json', {'repeat': repeat, 'identity': identity, 'report': report,
                'harness_error': None, 'original_bytes_unchanged': True, 'exit_code': 2 if phase=='before' else 0})
            log = write(root, prefix+'/log.json', {'fixture': True})
            runs.append({'receipt': receipt, 'report': raw, 'log': log, 'artifacts': [log]})
        manifest[phase] = {'identity': identity, 'runs': runs}
    return manifest


class FixPairTests(unittest.TestCase):
    def test_repeated_fix_and_control_are_test_only_without_training_approval(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); m = fixture(root); ref = write(root, 'pair.json', m)
            cases = review_pair(root/'pair.json', ref['sha256'])
            self.assertEqual([c['proposed_label'] for c in cases], ['reproduced_fix_pair', 'healthy_control'])
            self.assertTrue(all(not c['training_eligible'] and not c['human_reviewed'] for c in cases))
            result = build_fix_benchmark([(root/'pair.json', ref['sha256'])], root/'heldout')
            sealed = verify_seal(root/'heldout', result['seal_sha256'])
            self.assertEqual(sealed['counts'], {'train': 0, 'validation': 0, 'test': 2})
            with self.assertRaises(FileExistsError):
                build_fix_benchmark([(root/'pair.json', ref['sha256'])], root/'heldout')

    def test_missing_checks_harness_errors_and_copied_receipts_are_rejected(self):
        for defect in ['copied', 'harness', 'coverage', 'exit', 'environment', 'log_error']:
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as d:
                root = Path(d); m = fixture(root)
                if defect=='copied':
                    m['before']['runs'][1] = copy.deepcopy(m['before']['runs'][0])
                else:
                    r = m['after']['runs'][0]; receipt = json.loads((root/r['receipt']['path']).read_text())
                    report = receipt['report']
                    if defect=='harness': receipt['harness_error'] = 'timeout'
                    if defect=='exit': receipt['exit_code'] = 1
                    if defect=='coverage': report['passed'] = ['healthy control']
                    if defect=='environment': report['width'] = 640
                    if defect=='log_error': r['log'] = write(root, 'error-log.json', {'error': 'NullReferenceException: fixture'})
                    r['report'] = write(root, r['report']['path'], report)
                    r['receipt'] = write(root, r['receipt']['path'], receipt)
                ref = write(root, 'pair.json', m)
                with self.assertRaises(ValueError): review_pair(root/'pair.json', ref['sha256'])

    def test_changed_bytes_or_oracle_build_identity_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); m=fixture(root); ref=write(root, 'pair.json', m)
            (root/'before-0/log.json').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'changed'): review_pair(root/'pair.json', ref['sha256'])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); m=fixture(root); m['before']['identity']['assembly']='d'*64
            ref=write(root, 'pair.json', m)
            with self.assertRaisesRegex(ValueError, 'not bound'): review_pair(root/'pair.json', ref['sha256'])

    def test_pinned_manifest_and_symlink_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); m=fixture(root); ref=write(root, 'pair.json', m)
            (root/'pair.json').write_text('{}')
            with self.assertRaises(ValueError): review_pair(root/'pair.json', ref['sha256'])
            m=fixture(root); (root/'alias.json').symlink_to(root/'protocol.json')
            m['protocol']['path']='alias.json'; ref=write(root, 'pair.json', m)
            with self.assertRaisesRegex(ValueError,'symlinks'): review_pair(root/'pair.json', ref['sha256'])

    def test_probe_recomputes_activation_and_preserves_counterfactual_provenance(self):
        protocol={'format':'blood_modal_probe', 'expected_activation':{'blocked':False}}
        report={'error':None,'checks':[{'name':'blocked','expectedActivation':False,
            'actualActivation':True,'tapConsumed':True,'passed':False}]}
        self.assertEqual(check_results(report,protocol),{'blocked':False})
        report['checks'][0]['passed']=True
        with self.assertRaisesRegex(ValueError,'disagrees'):check_results(report,protocol)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);m=fixture(root);m['provenance']='controlled_fix_reversion';ref=write(root,'pair.json',m)
            self.assertTrue(all(c['synthetic'] for c in review_pair(root/'pair.json',ref['sha256'])))

    def test_flaky_results_remain_inconclusive(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);m=fixture(root);r=m['before']['runs'][1]
            receipt=json.loads((root/r['receipt']['path']).read_text()); report=receipt['report']
            report.update(passed=['seeded defect','healthy control'],failed=[],success=True);receipt['exit_code']=0
            r['report']=write(root,r['report']['path'],report);r['receipt']=write(root,r['receipt']['path'],receipt)
            ref=write(root,'pair.json',m)
            self.assertEqual(review_pair(root/'pair.json',ref['sha256'])[0]['proposed_label'],'inconclusive')

    def test_three_independent_families_still_cannot_enter_training(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); pairs=[]
            for number in range(3):
                directory=root/str(number);directory.mkdir();m=fixture(directory,str(number),f'Fixture {number}')
                # Distinct fixture capture bytes prevent a shared-artifact join.
                for section in ['before','after']:
                    for r in m[section]['runs']:
                        r['log']=write(directory,r['log']['path'],{'family':number})
                        r['artifacts']=[r['log']]
                m['protocol']=write(directory,'protocol.json',{**json.loads((directory/'protocol.json').read_text()),'scope':f'Fixture {number}'})
                m['oracle_audit']=write(directory,'audit.json',{**json.loads((directory/'audit.json').read_text()),'fixture':number})
                # Receipt/raw-report reuse conservatively joins fixtures; test
                # the explicit >2-group policy using unique harmless metadata.
                for section in ['before','after']:
                    for r in m[section]['runs']:
                        receipt=json.loads((directory/r['receipt']['path']).read_text());report=receipt['report'];report['fixture']=number
                        r['report']=write(directory,r['report']['path'],report);r['receipt']=write(directory,r['receipt']['path'],receipt)
                ref=write(directory,'pair.json',m);pairs.append((directory/'pair.json',ref['sha256']))
            s=build_fix_benchmark(pairs,root/'heldout');sealed=verify_seal(root/'heldout',s['seal_sha256'])
            self.assertEqual(sealed['independent_groups'],3)
            self.assertEqual(sealed['counts'],{'train':0,'validation':0,'test':6})


if __name__=='__main__':unittest.main()
