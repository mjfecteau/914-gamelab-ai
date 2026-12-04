import json
import tempfile
import unittest
from pathlib import Path

from gamelab.evidence_review import EvidenceIndex, build_review_pack, pending_case


class DatasetReviewTests(unittest.TestCase):
    def test_review_case_never_automatically_approves_training_or_rights(self):
        case = pending_case('game', 'score', 'repeated_runtime_oracle', 'defect_candidate', [])
        self.assertFalse(case['training_eligible']); self.assertFalse(case['human_reviewed'])
        self.assertIsNone(case['confirmed_label']); self.assertEqual(case['rights'], 'needs_review')
        self.assertEqual(case['split'], 'unassigned')

    def test_missing_evidence_is_not_hash_verified(self):
        with tempfile.TemporaryDirectory() as directory:
            result = EvidenceIndex().reference(Path(directory) / 'missing.png')
            self.assertEqual(result['status'], 'missing_or_not_local'); self.assertIsNone(result['sha256'])

    def test_historical_fix_summary_is_not_a_verified_fix_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root / 'knowledge/private/verified-source-extracts'; source.mkdir(parents=True)
            (source / 'blood-crown-035-summary.json').write_text(json.dumps({'baseVersion':'1','version':'2','resolvedFailures':['Modal controls fixed']}))
            result = build_review_pack(root, root / 'review')
            row = json.loads((root / 'review/review-queue.jsonl').read_text())
            self.assertEqual(row['proposed_label'], 'reported_fix_candidate')
            self.assertFalse(row['before_runtime_verified']); self.assertFalse(row['after_runtime_verified'])
            self.assertEqual(result['training_approved'], 0)

    def test_existing_review_pack_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); output=root/'review'; output.mkdir(); (output/'manual-review.json').write_text('keep')
            with self.assertRaises(FileExistsError): build_review_pack(root, output)
            self.assertEqual((output/'manual-review.json').read_text(), 'keep')

    def test_harness_failures_are_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); run=root/'outputs/game-benchmarks/runs/run'; run.mkdir(parents=True)
            (run/'report.json').write_text(json.dumps({'status':'incomplete','attempts':[{},{}]}))
            result=build_review_pack(root,root/'review')
            self.assertEqual(result['cases'],0); self.assertEqual(len(result['excluded_runs']),1)


if __name__ == '__main__': unittest.main()
