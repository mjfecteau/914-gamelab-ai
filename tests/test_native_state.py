import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gamelab.native_state import (SYSTEM, BLOOD, TUKTUK, EXCLUDED, encoded, sha,
    tuk_observation, blood_observation, messages, score, verify_bundle, evaluate, local_endpoint, deterministic_verdict)


def bundle(root, count=2):
    root.mkdir()
    inputs=[{'id':str(i),'game':'Synthetic fixture','requirement':'speed > 4 m/s',
             'scope':'Synthetic validator test','observations':[{'speed':5}]} for i in range(count)]
    gold=[{'id':r['id'],'expected':'healthy','family_id':'synthetic'} for r in inputs]
    hashes={}
    for name, rows in [('inputs.jsonl',inputs),('gold.jsonl',gold),('review.jsonl',[])]:
        raw=b''.join(encoded(r)+b'\n' for r in rows);(root/name).write_bytes(raw);hashes[name]=sha(raw)
    manifest={'file_sha256':hashes,'system_sha256':sha(SYSTEM.encode()),'source_heldout_seal':'fixture',
              'scope':'Synthetic validator fixture'}
    seal=sha(encoded(manifest));manifest['bundle_seal_sha256']=seal
    (root/'manifest.json').write_bytes(encoded(manifest))
    return seal


class Response(io.BytesIO):
    def __init__(self, value): super().__init__(encoded(value))


def completion(verdict='healthy', finish='stop'):
    return Response({'model':'fixture-base','choices':[{'finish_reason':finish,
        'message':{'content':json.dumps({'verdict':verdict,'reason':'Synthetic fixture'})}}],
        'usage':{'completion_tokens':10}})


class NativeStateTests(unittest.TestCase):
    def test_deterministic_comparator_abstains_on_unknown_or_inconsistent_observations(self):
        requirement=next(iter(TUKTUK.values()))[1]
        self.assertEqual(deterministic_verdict({'requirement':requirement,'observations':[{'finalTilt':0},{'finalTilt':30}]}),'insufficient')
        self.assertEqual(deterministic_verdict({'requirement':'An uninstrumented visual claim','observations':[{'expected':'healthy'}]}),'insufficient')

    def test_resume_preserves_all_finished_answers_and_only_requests_missing_ids(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);seal=bundle(root/'bundle')
            with patch('gamelab.native_state.urlopen',side_effect=[Response({'data':[{'id':'fixture-base'}]}),completion(),TimeoutError('fixture')]):
                evaluate(root/'bundle',root/'first',expected_seal=seal,endpoint='http://localhost:9000/v1',model='fixture-base')
            prior=(root/'first/responses.jsonl').read_bytes();checksum=sha(prior)
            with patch('gamelab.native_state.urlopen',side_effect=[Response({'data':[{'id':'fixture-base'}]}),completion()]) as calls:
                result=evaluate(root/'bundle',root/'continued',expected_seal=seal,endpoint='http://localhost:9000/v1',model='fixture-base',resume_from=root/'first',expected_resume_sha256=checksum)
            self.assertEqual(calls.call_count,2);self.assertEqual(result['completed_cases'],2)
            self.assertEqual(result['metrics']['accuracy'],1)
            self.assertTrue((root/'continued/responses.jsonl').read_bytes().startswith(prior))
            (root/'first/responses.jsonl').write_bytes(prior+b' ')
            with self.assertRaisesRegex(ValueError,'changed'):
                evaluate(root/'bundle',root/'bad',expected_seal=seal,endpoint='http://localhost:9000/v1',model='fixture-base',resume_from=root/'first',expected_resume_sha256=checksum)

    def test_request_profile_is_recorded_and_cannot_change_during_resume(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);seal=bundle(root/'bundle')
            with patch('gamelab.native_state.urlopen',side_effect=[Response({'data':[{'id':'fixture-base'}]}),completion(),TimeoutError('fixture')]) as calls:
                result=evaluate(root/'bundle',root/'first',expected_seal=seal,endpoint='http://localhost:9000/v1',model='fixture-base',request_profile='vllm_qwen_nonthinking_v1')
            body=json.loads(calls.call_args_list[1].args[0].data)
            self.assertFalse(body['chat_template_kwargs']['enable_thinking']);self.assertNotIn('cache_prompt',body)
            self.assertEqual(result['request_profile'],'vllm_qwen_nonthinking_v1')
            checksum=sha((root/'first/responses.jsonl').read_bytes())
            with self.assertRaisesRegex(ValueError,'changed'):
                evaluate(root/'bundle',root/'wrong-profile',expected_seal=seal,endpoint='http://localhost:9000/v1',model='fixture-base',resume_from=root/'first',expected_resume_sha256=checksum)
            self.assertFalse((root/'wrong-profile').exists())

    def test_model_input_allowlist_omits_gold_phase_and_native_verdict(self):
        row={'game':'Fixture','requirement':'speed > 4','scope':'test','observations':[{'speed':5}],
             'id':'before-defect','phase':'before','expected':'defect','passed':False,'family_id':'hidden'}
        sent=messages(row)
        self.assertEqual(json.loads(sent[1]['content']),{k:row[k] for k in ['game','requirement','scope','observations']})
        self.assertEqual(sent[0]['content'],SYSTEM)

    def test_numeric_oracles_use_strict_boundaries_and_horizontal_distance(self):
        titles=list(TUKTUK)
        report={'trials':[{'name':'disturbed-pose','finalTilt':3,'forwardSpeed':5,
            'initialPosition':dict(x=0,y=0,z=0),'endPosition':dict(x=0,y=99,z=8)}]}
        self.assertFalse(tuk_observation(report,titles[0])[2]);self.assertFalse(tuk_observation(report,titles[1])[2])
        report['trials'][0]['endPosition']['z']=8.1;self.assertTrue(tuk_observation(report,titles[1])[2])
        report['trials'][0]['forwardSpeed']=float('nan')
        with self.assertRaises(ValueError):tuk_observation(report,titles[1])
        self.assertEqual(len(EXCLUDED),6)
        self.assertIn('after the later reverse',EXCLUDED['unsticking steering preserves the solid wall boundary'])

    def test_modal_oracle_uses_preconditions_and_raw_activation(self):
        title=next(iter(BLOOD))
        report={'checks':[{'name':title,'actualActivation':True,'tapConsumed':True,
                           'passed':True,'expectedActivation':True}]}
        self.assertFalse(blood_observation(report,title)[2])
        report['checks'][0].update(actualActivation=False,tapConsumed=False)
        self.assertTrue(blood_observation(report,title)[2])

    def test_bundle_external_seal_catches_changed_inputs_and_gold(self):
        for name in ['inputs.jsonl','gold.jsonl']:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as d:
                root=Path(d)/'bundle';seal=bundle(root);verify_bundle(root,seal)
                (root/name).write_text('{}\n')
                with self.assertRaises(ValueError):verify_bundle(root,seal)

    def test_abstention_and_invalid_results_do_not_inflate_accuracy_or_recall(self):
        rows=[{'expected':'defect','verdict':'insufficient'},{'expected':'healthy','verdict':None},
              {'expected':'healthy','verdict':'defect'},{'expected':'healthy','verdict':'healthy'}]
        m=score(rows);self.assertEqual(m['accuracy'],.25);self.assertEqual(m['defect_recall'],0)
        self.assertEqual(m['false_positive_rate'],1/3);self.assertEqual(m['decision_coverage'],.5)
        self.assertEqual(m['abstentions'],1);self.assertEqual(m['invalid'],1)

    def test_exact_model_and_bounded_complete_run(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);seal=bundle(root/'bundle')
            with patch('gamelab.native_state.urlopen',side_effect=[Response({'data':[{'id':'fixture-base'}]}),completion(),completion()]) as calls:
                result=evaluate(root/'bundle',root/'run',expected_seal=seal,endpoint='http://127.0.0.1:9000/v1',model='fixture-base')
            self.assertEqual(result['metrics']['accuracy'],1);self.assertEqual(result['completed_cases'],2)
            body=json.loads(calls.call_args_list[1].args[0].data)
            self.assertEqual(body['max_tokens'],256);self.assertFalse(body['stream'])
            self.assertNotIn('expected',body['messages'][1]['content'])
            self.assertFalse(result['model_trained']);self.assertIsNone(result['gpu_memory_bytes'])
            with self.assertRaises(FileExistsError):
                evaluate(root/'bundle',root/'run',expected_seal=seal,endpoint='http://127.0.0.1:9000/v1',model='fixture-base')

    def test_failed_or_mismatched_requests_keep_partial_evidence_without_accuracy(self):
        for last in [TimeoutError('fixture queue timeout'),Response({'model':'different','choices':[]})]:
            with self.subTest(last=type(last).__name__),tempfile.TemporaryDirectory() as d:
                root=Path(d);seal=bundle(root/'bundle')
                with patch('gamelab.native_state.urlopen',side_effect=[Response({'data':[{'id':'fixture-base'}]}),completion(),last]):
                    result=evaluate(root/'bundle',root/'run',expected_seal=seal,endpoint='http://127.0.0.1:9000/v1',model='fixture-base')
                self.assertEqual(result['completed_cases'],1);self.assertIsNone(result['metrics'])
                self.assertEqual(len((root/'run/responses.jsonl').read_text().splitlines()),1)

    def test_nonlocal_endpoint_and_truncated_answers_are_not_accepted(self):
        for endpoint in ['https://example.com/v1','http://192.168.1.2/v1','http://u:p@localhost/v1','http://localhost/v1?x=y']:
            with self.assertRaises(ValueError):local_endpoint(endpoint)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);seal=bundle(root/'bundle',1)
            with patch('gamelab.native_state.urlopen',side_effect=[Response({'data':[{'id':'fixture-base'}]}),completion(finish='length')]):
                result=evaluate(root/'bundle',root/'run',expected_seal=seal,endpoint='http://localhost:9000/v1',model='fixture-base')
            self.assertEqual(result['metrics']['accuracy'],0);self.assertEqual(result['metrics']['invalid'],1)


if __name__=='__main__':unittest.main()
