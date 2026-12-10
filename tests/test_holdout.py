import json,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from gamelab.evidence_review import EvidenceIndex
from gamelab.holdout import seal_cases,verify_seal,seal_digest

def case(id,family,hashes=()):
 return {'id':id,'family_id':family,'game':'Fixture','human_reviewed':False,'training_eligible':False,'rights':'needs_review','evidence':[{'sha256':h*64,'status':'bytes_hashed'} for h in hashes]}
class HoldoutTests(unittest.TestCase):
 def test_transitive_family_and_artifact_links_stay_together(self):
  rows=[case('a','fall',['a']),case('b','fall',['b']),case('c','collision',['b']),case('d','score',['c']),case('e','timer',['d'])]
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'sealed';m=seal_cases(rows,out)
   self.assertEqual(len({m['assignment'][x] for x in ['a','b','c']}),1);self.assertEqual(m['independent_groups'],3);self.assertTrue(all(m['counts'].values()));self.assertEqual(verify_seal(out),m);self.assertFalse(m['training_ready']);self.assertEqual(m['training_approved'],0)
 def test_order_does_not_change_assignments_and_previous_seal_is_preserved(self):
  with tempfile.TemporaryDirectory() as d:
   rows=[case('a','a'),case('b','b'),case('c','c')];a=seal_cases(rows,Path(d)/'a');b=seal_cases(rows[::-1],Path(d)/'b');self.assertEqual(a['assignment'],b['assignment'])
   with self.assertRaises(FileExistsError):seal_cases(rows,Path(d)/'a')
 def test_tiny_packs_are_test_only_and_changed_cases_or_splits_are_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'sealed';m=seal_cases([case('a','same'),case('b','same')],out);self.assertEqual(m['counts'],{'train':0,'validation':0,'test':2});m['assignment']['b']='train';(out/'manifest.json').write_text(json.dumps(m))
   m['seal_sha256']=seal_digest(m);(out/'manifest.json').write_text(json.dumps(m))
   with self.assertRaisesRegex(ValueError,'leaked'):verify_seal(out)
   (out/'cases.jsonl').write_text('{}\n')
   with self.assertRaisesRegex(ValueError,'changed'):verify_seal(out)
 def test_duplicate_ids_cannot_inflate_independent_examples(self):
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(ValueError):seal_cases([case('a','a'),case('a','b')],Path(d)/'sealed')
 def test_reader_timeout_never_yields_a_verified_checksum_or_partial_text(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'file';path.write_text('fixture')
   with patch('gamelab.evidence_review.subprocess.run',side_effect=subprocess.TimeoutExpired('reader',.01)):
    index=EvidenceIndex(timeout_seconds=.01);result=index.reference(path);self.assertIsNone(index.read_text(path))
   self.assertIsNone(result['sha256']);self.assertEqual(result['status'],'read_unavailable_or_timed_out')

class MissingArtifactTests(unittest.TestCase):
 def test_assignment_changes_are_bound_to_an_external_seal(self):
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'sealed';m=seal_cases([case('a','a'),case('b','b'),case('c','c')],out);expected=m['seal_sha256'];self.assertEqual(verify_seal(out,expected),m)
   m['assignment']['a']='train' if m['assignment']['a']!='train' else 'test';(out/'manifest.json').write_text(json.dumps(m))
   with self.assertRaisesRegex(ValueError,'assignments changed'):verify_seal(out)
   m['seal_sha256']=seal_digest(m);(out/'manifest.json').write_text(json.dumps(m))
   with self.assertRaisesRegex(ValueError,'assignments changed'):verify_seal(out,expected)
 def test_shared_unavailable_source_still_cannot_cross_splits(self):
  rows=[case('a','fall'),case('b','collision'),case('c','score'),case('d','timer')]
  for row in rows[:2]:row['evidence']=[{'path':'/private/unavailable-shared-report','status':'read_unavailable_or_timed_out','sha256':None}]
  with tempfile.TemporaryDirectory() as d:
   m=seal_cases(rows,Path(d)/'sealed');self.assertEqual(m['assignment']['a'],m['assignment']['b']);self.assertEqual(m['independent_groups'],3)

if __name__=='__main__':unittest.main()
