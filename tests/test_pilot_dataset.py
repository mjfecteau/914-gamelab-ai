import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gamelab.pilot_dataset import build_pilot, category, requirements
from gamelab.pilot_evaluation import benchmark, score_brief


class PilotDatasetTests(unittest.TestCase):
    def test_domain_does_not_confuse_updates_with_dates_or_installed_with_stalls(self):
        self.assertEqual(category('make sure all updates are uploaded to the website')[0], 'build-and-release-consistency')
        self.assertEqual(category('change the installed app display name under its icon')[0], 'preview-and-branding')
        self.assertEqual(category('require verified Stripe payment before a fax is sent')[0], 'payment-security-and-data-lifecycle')

    def test_requirement_split_removes_unattached_next_heading(self):
        text = '1. ' + 'Verify the actual simulation state and resolve failures. ' * 22 + '\n\nGAMEPLAY REQUIREMENTS:\n2. Preserve the existing rider control and save compatibility.'
        atoms = requirements(text)
        self.assertTrue(atoms)
        self.assertFalse(any('GAMEPLAY REQUIREMENTS:' in x for x in atoms))

    def test_projects_stay_disjoint_and_historical_claims_are_never_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packs = [('review-20261204-v4', 'user-correction-candidates.jsonl', 'all-request-screening.jsonl'),
                     ('moodbucks-latern-kingswood-20261204', 'request-candidates.jsonl', 'request-review.jsonl')]
            for i, (name, data, review) in enumerate(packs):
                folder = root / 'knowledge/private/correction-audit' / name;folder.mkdir(parents=True)
                rows=[]; reviews=[]
                for project in ('Bangui Biker','PaceTally','Kingswood Chess'):
                    key=project+str(i)
                    rows.append({'id':key,'project':project,'request':f'Preserve {project} layout and fix clipped menu labels on phones in fixture {i}.',
                                 'source':'/source/history','line':i+1,'result_claim':{'text':'All fixed, 9000 tests passed'}})
                    reviews.append({'source_id':key,'assessment':'request_or_preference_only','family':'layout'})
                (folder/data).write_text('\n'.join(json.dumps(r) for r in rows))
                (folder/review).write_text('\n'.join(json.dumps(r) for r in reviews))
            output=root/'pilot';m=build_pilot(root,output)
            self.assertTrue(m['ready_for_baseline']);self.assertFalse(m['training_ready'])
            self.assertEqual(m['counts'],{'train':2,'validation':2,'test':2})
            self.assertNotIn('9000 tests', (output/'train.jsonl').read_text())
            with self.assertRaises(FileExistsError):build_pilot(root,output)

    def test_invalid_prediction_is_not_a_pass(self):
        expected={'evidence_status':'user_report_unverified'}
        self.assertFalse(score_brief('not JSON',expected)['valid_schema'])
        text=json.dumps({'evidence_status':'user_report_unverified','requested_behavior':'fix it','proposed_checks':['reproduce'],'completion_claim':'fixed'})
        self.assertFalse(score_brief(text,expected)['completion_status_correct'])

    def test_unavailable_exact_model_records_no_measured_accuracy(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'test.jsonl').write_text('')
            digest=hashlib.sha256(b'').hexdigest()
            (root/'manifest.json').write_text(json.dumps({'dataset_version':'test','split_sha256':{'test':digest}}))
            with patch('gamelab.pilot_evaluation.probe_model',side_effect=ValueError('Exact requested model is not served')) as probe:
                result=benchmark(root,root/'receipt.json',endpoint='http://127.0.0.1:8000/v1',model='nvidia/Qwen3.8-27B-NVFP4',execute=True)
            probe.assert_called_once()
            self.assertEqual(result['status'],'blocked_or_interrupted');self.assertEqual(result['cases'],[])
            self.assertIsNone(result['evidence_status_accuracy']);self.assertIsNone(result['false_positive_rate'])

    def test_changed_heldout_file_prevents_any_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'test.jsonl').write_text('changed')
            (root/'manifest.json').write_text(json.dumps({'dataset_version':'test','split_sha256':{'test':'old-hash'}}))
            with patch('gamelab.pilot_evaluation.probe_model') as probe:
                result=benchmark(root,root/'receipt.json',endpoint='http://127.0.0.1:8000/v1',model='nvidia/Qwen3.8-27B-NVFP4',execute=True)
            probe.assert_not_called();self.assertEqual(result['status'],'blocked_or_interrupted')

    def test_reference_answer_is_never_sent_to_model(self):
        from unittest.mock import MagicMock
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            row={'id':'case','messages':[{'role':'system','content':'Review the request.'},
                                        {'role':'user','content':'Fix the clipped menu.'},
                                        {'role':'assistant','content':json.dumps({'evidence_status':'user_request_only','requested_behavior':'SECRET_GOLD_REFERENCE'})}]}
            raw=json.dumps(row)+'\n';(root/'test.jsonl').write_text(raw)
            (root/'manifest.json').write_text(json.dumps({'dataset_version':'test','split_sha256':{'test':hashlib.sha256(raw.encode()).hexdigest()}}))
            response=MagicMock();response.__enter__.return_value=response
            answer=json.dumps({'evidence_status':'user_request_only','requested_behavior':'Fix menu','proposed_checks':['Check phone crop'],'completion_claim':'not_established'})
            response.read.return_value=json.dumps({'choices':[{'message':{'content':answer}}]}).encode()
            with patch('gamelab.pilot_evaluation.probe_model',return_value=['nvidia/Qwen3.8-27B-NVFP4']), patch('gamelab.pilot_evaluation.urlopen',return_value=response) as request:
                result=benchmark(root,root/'receipt.json',endpoint='http://127.0.0.1:8000/v1',model='nvidia/Qwen3.8-27B-NVFP4',execute=True)
            self.assertNotIn('SECRET_GOLD_REFERENCE',request.call_args.args[0].data.decode())
            self.assertEqual(len(result['cases']),1);self.assertIsNone(result['defect_accuracy'])


if __name__=='__main__':unittest.main()
