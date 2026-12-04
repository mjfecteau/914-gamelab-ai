import hashlib
import hmac
import unittest
from unittest.mock import patch

from gamelab.domain import CampaignSpec, digest
from gamelab.engine import compare_runs, findings_from_attempts
from gamelab.metrics import gameplay_metrics
from gamelab.models import LocalModel
from gamelab.regression import select_regressions, verify_github_signature


class EvidenceTests(unittest.TestCase):
    def spec(self):return CampaignSpec(game='test',version='1',url='http://127.0.0.1:9151/',steps=0)
    def failure(self):return {'name':'score nonnegative','category':'progression','passed':False,'expected':0,'actual':-10,'evidence':'attempt-1/final.png','severity':'high'}

    def test_single_failed_observation_never_confirms(self):
        findings=findings_from_attempts(self.spec(),[{'checks':[self.failure()]},{'checks':[]}],{})
        self.assertEqual(findings[0]['status'],'observation')
        self.assertEqual(findings[0]['reproduction_frequency'],{'attempted':2,'reproduced':1})

    def test_duplicate_checks_in_one_attempt_cannot_fake_reproduction(self):
        findings=findings_from_attempts(self.spec(),[{'checks':[self.failure(),self.failure()]},{'checks':[]}],{})
        self.assertEqual(findings[0]['status'],'observation')
        self.assertEqual(findings[0]['reproduction_frequency']['reproduced'],1)

    def test_duplicate_campaign_oracles_are_rejected(self):
        check={'name':'score','category':'progression','selector':'#score','check':'number_min','expected':0}
        with self.assertRaises(ValueError):CampaignSpec(game='g',version='1',url='http://127.0.0.1/',assertions=[check,check])

    def test_repeated_oracle_has_complete_bug_record(self):
        findings=findings_from_attempts(self.spec(),[{'checks':[self.failure()]},{'checks':[self.failure()]}],{'browser':'verified browser'})
        finding=findings[0];self.assertEqual(finding['status'],'confirmed')
        for key in ['id','severity','priority','game_version','environment','evidence','reproduction_steps','expected_behavior','actual_behavior','reproduction_frequency','logs','suggested_root_cause','suggested_corrective_action','confidence']:
            self.assertIn(key,finding)
        self.assertIn('Not established',finding['suggested_root_cause'])

    def test_not_retested_does_not_become_fixed(self):
        key=digest({'game':'test','name':'score nonnegative','category':'progression'})
        previous={'findings':[{'fingerprint':key,'status':'confirmed'}]}
        current={'findings':[],'spec':{'game':'test'},'attempts':[{'checks':[]}]}
        self.assertEqual(compare_runs(previous,current)['not_retested'],[key])
        self.assertEqual(compare_runs(previous,current)['not_reproduced'],[])

    def test_reasoner_validated_action_and_hypotheses(self):
        model=LocalModel()
        with patch.object(model,'chat',return_value=({'choices':[{'message':{'content':'{"action":{"kind":"key","key":"ArrowRight"},"hypotheses":["May be stuck"]}'}}]},.2)):
            plan=model.plan({'text':'screen'},b'png')
        self.assertEqual(plan['action'].key,'ArrowRight');self.assertEqual(plan['hypotheses'],['May be stuck'])

    def test_reasoner_rejects_code_execution_request(self):
        model=LocalModel()
        with patch.object(model,'chat',return_value=({'choices':[{'message':{'content':'{"action":{"kind":"shell","key":"rm -rf /"}}'}}]},.2)):
            with self.assertRaises(ValueError):model.plan({},b'png')

    def test_regression_selection_preserves_smoke_floor(self):
        result=select_regressions(['Assets/ChessLegalMoves.cs','src/touch-controls.js','menu.css'])
        self.assertTrue({'chess_rules','controls','ui','browser_smoke','uncaught_exceptions'}.issubset(result['selected']))
        self.assertEqual(select_regressions(['README.md'])['selected'],['browser_smoke','uncaught_exceptions'])

    def test_github_hmac_rejects_mutation(self):
        body=b'{"commit":"abc"}';signature='sha256='+hmac.new(b'local-test-secret',body,hashlib.sha256).hexdigest()
        self.assertTrue(verify_github_signature(body,signature,'local-test-secret'))
        self.assertFalse(verify_github_signature(body+b' ',signature,'local-test-secret'))

    def test_metrics_do_not_invent_engagement(self):
        result=gameplay_metrics([{'actions':[{'step':0,'action':{'kind':'key','key':'ArrowRight'},'at_seconds':2}], 'state_hashes':['same','same']}])
        self.assertIsNone(result['entertainment_prediction']);self.assertIsNone(result['human_frustration'])
        self.assertEqual(result['dom_state_unique_fraction'],.5)


if __name__=='__main__':unittest.main()
