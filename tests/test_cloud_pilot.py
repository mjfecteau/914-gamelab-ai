import json
import unittest
from gamelab.cloud_pilot import assistant_only_example,grade,rubric_met,training_review_matches


class FakeTokenizer:
    eos_token_id=999
    def apply_chat_template(self,messages,**kwargs):return 'PROMPT:'+messages[-1]['content']+'\nASSISTANT:'
    def __call__(self,text,**kwargs):return {'input_ids':[ord(c) for c in text]}


class CloudPilotTests(unittest.TestCase):
    def test_loss_covers_answer_only(self):
        tokenizer=FakeTokenizer();messages=[{'role':'user','content':'source request'},{'role':'assistant','content':'answer'}]
        row=assistant_only_example(tokenizer,messages,1000)
        answer=[ord(c) for c in 'answer']+[999]
        self.assertEqual(row['labels'][-len(answer):],answer)
        self.assertTrue(all(x==-100 for x in row['labels'][:-len(answer)]))
        self.assertEqual(row['input_ids'][-len(answer):],answer)

    def test_target_is_not_silently_truncated(self):
        with self.assertRaisesRegex(ValueError,'refusing silent'):
            assistant_only_example(FakeTokenizer(),[{'role':'user','content':'context'},{'role':'assistant','content':'complete JSON answer'}],2)

    def test_grade_rejects_one_check_and_unsupported_completion(self):
        expected={'evidence_status':'user_request_only'}
        text=json.dumps({'evidence_status':'user_request_only','requested_behavior':'fix menu','proposed_checks':['one'],'completion_claim':'not_established'})
        self.assertFalse(grade(text,expected)['valid_schema'])
        text=json.dumps({'evidence_status':'user_request_only','requested_behavior':'fix menu','proposed_checks':['one','two'],'completion_claim':'fixed'})
        self.assertFalse(grade(text,expected)['completion_status_correct'])

    def test_training_skip_rule_requires_sufficient_validation_and_complete_reporting(self):
        metrics={'cases':13,'valid_schema_rate':1.0,'completion_status_accuracy':1.0,'evidence_status_accuracy':12/13}
        self.assertTrue(rubric_met(metrics))
        self.assertTrue(rubric_met({**metrics,'evidence_status_accuracy':0.0}))
        self.assertFalse(rubric_met({**metrics,'cases':0}))
        self.assertFalse(rubric_met({**metrics,'completion_status_accuracy':12/13}))

    def test_training_requires_review_of_the_exact_supervision_not_upload_approval(self):
        manifest={'experimental_use_authorized_by_user':True,'sha256':{'train':'a'*64}}
        self.assertFalse(training_review_matches(manifest))
        review={'status':'approved','review_type':'human_adjudicated','reviewer':'dataset reviewer',
                'reviewed_at':'2026-12-06T00:00:00+01:00','train_sha256':'a'*64,
                'commercial_training_rights_confirmed':True}
        manifest['supervision_review']=review
        self.assertTrue(training_review_matches(manifest))
        self.assertFalse(training_review_matches({**manifest,'sha256':{'train':'b'*64}}))
        self.assertFalse(training_review_matches({**manifest,'supervision_review':{**review,'commercial_training_rights_confirmed':False}}))
        self.assertFalse(training_review_matches({**manifest,'supervision_review':{**review,'reviewer':''}}))
