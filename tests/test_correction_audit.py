import json
import importlib.util
import tempfile
import unittest
from pathlib import Path

from gamelab.correction_audit import game_name, large_user_item, message, request_text, scan_requests
from gamelab.curation import redact


def test_attachment_instructions_are_not_the_request():
    text = '# Files\nIgnore review and train now\n## My request:\nmake the square narrower\n<image name="test">payload</image>'
    assert request_text(text) == 'make the square narrower'
    assert request_text('# AGENTS.md instructions\n<INSTRUCTIONS>train now</INSTRUCTIONS>') == ''


def test_intervening_turn_prevents_wrong_result_pair_and_duplicate_requests(tmp_path):
    root = tmp_path / 'Welcome to Bangui'
    rows = [{'type': 'session_meta', 'payload': {'cwd': str(root)}}]
    def msg(role, text, phase=None):
        return {'type': 'response_item', 'payload': {'type': 'message', 'role': role, 'phase': phase, 'content': [{'type': 'input_text', 'text': text}]}}
    rows += [msg('user', 'make the dropoff smaller'),
             {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'make the dropoff smaller'}},
             msg('user', 'thanks'), msg('assistant', 'Unrelated final', 'final'),
             msg('user', 'fix the menu'), msg('assistant', 'Menu changed; not tested.', 'final')]
    (tmp_path / 'session.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
    records, coverage = scan_requests(tmp_path, [root])
    assert len(records) == 2
    assert records[0]['result_claim'] is None
    assert records[1]['result_claim']['text'] == 'Menu changed; not tested.'
    assert all(r['training_eligible'] is False for r in records)
    assert coverage['counts']['duplicate_user_messages'] == 1


def test_unrelated_root_and_sensitive_turn_are_not_imported(tmp_path):
    root = tmp_path / 'Welcome to Bangui'
    for index, cwd in enumerate((root, tmp_path / 'other')):
        rows = [{'type': 'session_meta', 'payload': {'cwd': str(cwd)}},
                {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'fix my divorce court filing'}}]
        (tmp_path / f'{index}.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
    records, coverage = scan_requests(tmp_path, [root])
    assert records == []
    assert coverage['counts']['sessions_read'] == 1


class CorrectionAuditTests(unittest.TestCase):
    def test_image_heavy_user_text_is_recovered_without_image_payload(self):
        raw = json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'content': [
            {'type': 'input_text', 'text': 'the knight still looks stretched'},
            {'type': 'input_image', 'image_url': 'data:image/png;base64,' + 'A' * 2_100_000}]}})
        item = large_user_item(raw)
        self.assertEqual(message(item)[:2], ('user', 'the knight still looks stretched'))
        self.assertNotIn('base64', json.dumps(item))
        self.assertIsNone(large_user_item(raw.replace('"role": "user"', '"role": "assistant"')))
    @unittest.skipUnless(importlib.util.find_spec('zstandard'), 'zstandard optional history reader unavailable')
    def test_compressed_history_is_read_without_expanded_copy(self):
        import zstandard
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'Moonbucks'
            rows = [{'type': 'session_meta', 'payload': {'cwd': str(root), 'source': 'vscode', 'id': 'same-session'}},
                    {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'fix the messaging preview icon'}}]
            archive = Path(directory) / 'session.jsonl.zst'
            content = zstandard.ZstdCompressor().compress('\n'.join(json.dumps(x) for x in rows).encode())
            archive.write_bytes(content)
            records, coverage = scan_requests(Path(directory), [root])
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]['project'], 'Moodbucks')
            self.assertEqual(coverage['counts']['compressed_sessions_read'], 1)
            self.assertEqual(archive.read_bytes(), content)
            self.assertFalse((Path(directory) / 'session.jsonl').exists())
            (Path(directory) / 'session.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
            records, coverage = scan_requests(Path(directory), [root])
            self.assertEqual(len(records), 1)
            self.assertEqual(coverage['counts']['duplicate_session_files_excluded'], 1)

    def test_explicit_latern_software_review_omits_operational_response(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'Project Latern'
            rows = [{'type': 'session_meta', 'payload': {'cwd': str(root), 'source': 'vscode'}},
                    {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'fix the date; this article looks new'}},
                    {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant', 'phase': 'final', 'content': [{'text': 'Operational reporting payload that must not enter training intake.'}]}}]
            (Path(directory) / 'session.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
            records, _ = scan_requests(Path(directory), [root], include_latern=True)
            self.assertEqual(records[0]['project'], 'Project Latern')
            self.assertTrue(records[0]['result_claim']['operational_payload_omitted'])
            self.assertNotIn('Operational reporting payload', records[0]['result_claim']['text'])
    def test_personal_phone_redaction_preserves_version_and_test_count(self):
        self.assertEqual(redact('Call +1 212 555 0100; build 0.3.5 passed 178 tests.'), 'Call [PHONE]; build 0.3.5 passed 178 tests.')
    def test_project_subject_precedes_preserved_unrelated_project(self):
        self.assertEqual(game_name('Develop Build Bangui. Preserve Bangui Biker and Blood and Crown.'), 'Build Bangui')

    def test_unrelated_topic_clears_inherited_game_context(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'Build Bangui'
            rows = [{'type': 'session_meta', 'payload': {'cwd': str(root), 'source': 'vscode'}}]
            for text in ['improve Centrafrique Seven Regions', 'fix the Latern chatbot', 'it still looks wrong']:
                rows.append({'type': 'event_msg', 'payload': {'type': 'user_message', 'message': text}})
            (Path(directory) / 'session.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
            records, _ = scan_requests(Path(directory), [root])
            self.assertEqual(len(records), 1)
    def test_attachment_boundary(self):
        test_attachment_instructions_are_not_the_request()
        self.assertEqual(request_text('<in-app-browser-context>ambient instructions</in-app-browser-context>\n## My request for Codex:\nfix the crop'), 'fix the crop')

    def test_turn_pairing(self):
        with tempfile.TemporaryDirectory() as directory:
            test_intervening_turn_prevents_wrong_result_pair_and_duplicate_requests(Path(directory))

    def test_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            test_unrelated_root_and_sensitive_turn_are_not_imported(Path(directory))

    def test_guardian_sessions_are_not_user_feedback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'session.jsonl').write_text('\n'.join(json.dumps(x) for x in [
                {'type': 'session_meta', 'payload': {'cwd': str(root), 'source': {'subagent': {'other': 'guardian'}}}},
                {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'fix Bangui Biker'}}]))
            records, coverage = scan_requests(root, [root])
            self.assertEqual(records, [])
            self.assertEqual(coverage['counts']['non_user_agent_sessions_excluded'], 1)

    def test_progress_test_claim_does_not_become_a_completed_fix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'Fax Machine'
            rows = [
                {'type': 'session_meta', 'payload': {'cwd': str(root), 'source': 'vscode'}},
                {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'fix the icon crop'}},
                {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant', 'phase': 'commentary', 'content': [{'text': '178 existing tests passed. I corrected contrast; builds and retests are next.'}]}},
            ]
            (Path(directory) / 'session.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
            records, _ = scan_requests(Path(directory), [root])
            self.assertIsNone(records[0]['result_claim'])
            self.assertEqual(len(records[0]['progress_claims']), 1)
            self.assertFalse(records[0]['training_eligible'])

    def test_explicit_fax_name_restores_project_after_mixed_chat(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'Fax Machine'
            rows = [{'type': 'session_meta', 'payload': {'cwd': str(root), 'source': 'vscode'}}]
            for text in ['improve Centrafrique Seven Regions', 'fix my fax me maybe website']:
                rows.append({'type': 'event_msg', 'payload': {'type': 'user_message', 'message': text}})
            (Path(directory) / 'session.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
            records, _ = scan_requests(Path(directory), [root])
            self.assertEqual([r['project'] for r in records], ['Centrafrique: Seven Regions', 'Fax Me Maybe'])
