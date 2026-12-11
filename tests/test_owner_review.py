import copy,json,re,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from gamelab.owner_review import build_packet

class OwnerReviewTests(unittest.TestCase):
    def test_duplicate_cases_and_unreviewed_css_are_rejected_without_output(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);css=p/'css';css.write_text('test')
            with self.assertRaises(ValueError):build_packet([{'id':'a'},{'id':'a'}],p/'out',css)
            with self.assertRaises(ValueError):build_packet([{'id':'a'}],p/'out',css)
            self.assertFalse((p/'out').exists())

    def test_untrusted_titles_cannot_escape_data_script_or_approve_training(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);css=p/'css';css.write_text('/* synthetic CSS fixture */')
            row={'id':'fixture-a','game':'Synthetic','title':'</script><img src=x onerror=alert(1)>',
                'proposed_label':'healthy_control','human_reviewed':True,'training_eligible':True}
            original=copy.deepcopy(row)
            with patch('gamelab.owner_review.BOOTSTRAP_SRI','sha384-'+__import__('base64').b64encode(__import__('hashlib').sha384(css.read_bytes()).digest()).decode()):
                result=build_packet([row],p/'out',css)
            page=(p/'out/index.html').read_text();payload=json.loads(re.search(r'<script type="application/json" id="packet-data">(.*?)</script>',page,re.S).group(1))
            self.assertNotIn('<img src=x onerror',page);self.assertEqual(payload['cases'][0]['title'],row['title'])
            self.assertFalse(payload['cases'][0]['training_eligible']);self.assertFalse(payload['cases'][0]['human_reviewed'])
            self.assertEqual(result['human_approved'],0);self.assertEqual(row,original)
            self.assertIn("default-src &#x27;none&#x27;",page)

    def test_changed_media_is_rejected_and_previous_packets_are_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);css=p/'css';css.write_text('fixture');image=p/'source.png';image.write_bytes(b'changed')
            media=[{'title':'Fixture','note':'not real game evidence','assets':[{'path':str(image),'label':'fixture','sha256':'a'*64}]}]
            sri='sha384-'+__import__('base64').b64encode(__import__('hashlib').sha384(css.read_bytes()).digest()).decode()
            with patch('gamelab.owner_review.BOOTSTRAP_SRI',sri):
                with self.assertRaisesRegex(ValueError,'checksum'):build_packet([{'id':'a'}],p/'out',css,media)
                build_packet([{'id':'a'}],p/'out',css)
                with self.assertRaises(FileExistsError):build_packet([{'id':'a'}],p/'out',css)

    def test_evidence_is_hash_checked_copied_and_deduplicated(self):
        import hashlib,base64
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);css=p/'css';css.write_text('fixture');report=p/'report.json';report.write_text('{"actual":0}')
            evidence={'path':str(report),'sha256':hashlib.sha256(report.read_bytes()).hexdigest(),'bytes':report.stat().st_size}
            cases=[{'id':name,'evidence':[evidence]} for name in ['one','two']]
            sri='sha384-'+base64.b64encode(hashlib.sha384(css.read_bytes()).digest()).decode()
            with patch('gamelab.owner_review.BOOTSTRAP_SRI',sri):
                result=build_packet(cases,p/'out',css)
                self.assertEqual(result['evidence_reports'],1)
                copy=next((p/'out/assets').glob('evidence-*.json'))
                self.assertEqual(copy.read_bytes(),report.read_bytes())
                report.write_text('{"actual":1}')
                with self.assertRaisesRegex(ValueError,'checksum'):build_packet(cases,p/'changed',css)
                self.assertFalse((p/'changed').exists())

if __name__=='__main__':unittest.main()
