"""Synthetic transport diagnostics; model requests are always mocked."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import signal
import time
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('qwen_video_diagnostic', ROOT / 'scripts/diagnose_qwen_video_transport.py')
diagnostic = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(diagnostic)


def window(path, **updates):
    value = {'model': diagnostic.q.MODEL, 'revision': diagnostic.q.REVISION,
             'phase': 'post_baseline_diagnostics', 'status': 'completed_with_modality_failures',
             'metrics': {'cases': 18, 'correct': 17}, 'inference_started': True,
             'container_stopped': False, 'post_baseline_hold_completed': False,
             'post_baseline_diagnostics_excluded_from_benchmark_metrics': True}
    value.update(updates)
    path.mkdir(exist_ok=True)
    (path / 'window-result.json').write_text(json.dumps(value))
    return value


def fake_decode(path, first, executable, deadline):
    frames = [first.encode() + bytes([index]) for index in range(8)]
    return {'fixture': path.name, 'sha256': first, 'frames': [{'sha256': str(index)} for index in range(8)]}, frames


class TransportDiagnosticTests(unittest.TestCase):
    def test_import_and_plan_only_never_request_or_create_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(diagnostic, 'chat') as request, contextlib.redirect_stdout(io.StringIO()) as stream:
                code = diagnostic.main(['--run-dir', str(root / 'missing'), '--video-fixture', str(root / 'red-blue.mp4'), '--output', str(root / 'out.json')])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(stream.getvalue())['mode'], 'plan_only')
            request.assert_not_called()
            self.assertFalse((root / 'out.json').exists())

    def test_phase_identity_primary_metrics_and_hold_guards_refuse_requests(self):
        invalid = [{'phase': 'baseline'}, {'model': 'different'}, {'revision': 'different'},
                   {'metrics': None}, {'metrics': {'cases': 17}}, {'status': 'incomplete'},
                   {'post_baseline_hold_completed': True}, {'container_stopped': True}]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for index, values in enumerate(invalid):
                with self.subTest(values=values):
                    run = root / str(index)
                    window(run, **values)
                    with patch.object(diagnostic, 'chat') as request:
                        with self.assertRaises(diagnostic.WindowGuardError):
                            diagnostic.run_diagnostics(run, root / 'red-blue.mp4', root / ('out' + str(index)))
                    request.assert_not_called()

    def test_phase_rechecked_after_every_completed_request_without_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / 'run';window(run)
            output = root / 'out.json'
            calls = []
            def answer(content, timeout):
                calls.append((content, timeout))
                saved = json.loads(output.read_text())
                self.assertEqual(saved['attempts'][-1]['status'], 'request_started')
                self.assertLessEqual(timeout, 30)
                window(run, phase='finished', container_stopped=True)
                return {'text': 'WRONG', 'finish_reason': 'stop', 'request_sha256': diagnostic.request_hash(content)}
            with patch.object(diagnostic, 'ffmpeg_version', return_value=('synthetic', 'synthetic ffmpeg')), \
                 patch.object(diagnostic, 'decode_fixture', side_effect=fake_decode):
                report = diagnostic.run_diagnostics(run, root / 'red-blue.mp4', output, chat_fn=answer)
            self.assertEqual(len(calls), 1)
            self.assertFalse(report['attempts'][0]['pass'])
            self.assertEqual(report['attempts'][1]['status'], 'blocked_no_request')
            self.assertEqual(report['requests_sent'], 1)
            self.assertEqual(report['status'], 'stopped_guard_or_deadline')
            with self.assertRaises(FileExistsError):
                # Restore phase first; an existing report must not cause completed requests to repeat.
                window(run)
                diagnostic.run_diagnostics(run, root / 'red-blue.mp4', output, chat_fn=answer)
            self.assertEqual(len(calls), 1)

    def test_http_error_saved_and_opposite_controls_are_distinct_bounded_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);run = root / 'run';window(run)
            calls = []
            def rejected(content, timeout):
                calls.append(diagnostic.request_hash(content))
                self.assertLessEqual(timeout, 30)
                raise diagnostic.ChatResponseError(400, 'Unsupported synthetic transport', body_truncated=False)
            with patch.object(diagnostic, 'ffmpeg_version', return_value=('synthetic', 'synthetic ffmpeg')), \
                 patch.object(diagnostic, 'decode_fixture', side_effect=fake_decode):
                report = diagnostic.run_diagnostics(run, root / 'red-blue.mp4', root / 'out.json', chat_fn=rejected)
            self.assertEqual(len(calls), 4)
            self.assertEqual(len(set(calls)), 4)
            self.assertEqual(len({(a['transport'], a['fixture']) for a in report['attempts']}), 4)
            self.assertTrue(all(a['error']['http_status'] == 400 for a in report['attempts']))
            self.assertTrue(all(a['request_sha256'] for a in report['attempts']))
            self.assertEqual(report['status'], 'completed_with_failures')
            self.assertFalse(report['native_mp4_qualified'])

    def test_deadline_prevents_another_request_and_budget_cannot_expand(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);run = root / 'run';window(run)
            with self.assertRaises(ValueError):
                diagnostic.run_diagnostics(run, root / 'red-blue.mp4', root / 'bad.json', max_seconds=181)
            clock = {'now': 0};calls = []
            def answer(content, timeout):
                calls.append(timeout);clock['now'] = 2
                return {'text': 'RED THEN BLUE', 'finish_reason': 'stop'}
            with patch.object(diagnostic, 'ffmpeg_version', return_value=('synthetic', 'synthetic ffmpeg')), \
                 patch.object(diagnostic, 'decode_fixture', side_effect=fake_decode), \
                 patch.object(diagnostic.time, 'monotonic', side_effect=lambda: clock['now']):
                report = diagnostic.run_diagnostics(run, root / 'red-blue.mp4', root / 'out.json', max_seconds=1, chat_fn=answer)
            self.assertEqual(calls, [1])
            self.assertEqual(report['requests_sent'], 1)
            self.assertEqual(report['status'], 'stopped_guard_or_deadline')

    @unittest.skipUnless(hasattr(signal, 'setitimer'), 'POSIX wall timer required')
    def test_wall_bound_interrupts_slow_client_and_restores_timer_handler(self):
        previous = signal.getsignal(signal.SIGALRM)
        start = time.monotonic()
        with self.assertRaises(diagnostic.DiagnosticDeadline):
            with diagnostic.wall_bound(0.02):
                time.sleep(0.3)
        self.assertLess(time.monotonic() - start, 0.3)
        self.assertEqual(signal.getsignal(signal.SIGALRM), previous)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)

    def test_error_media_payload_is_omitted_from_saved_output(self):
        self.assertEqual(diagnostic.safe_text('bad data:video/jpeg;base64,SECRETFRAME,OTHERFRAME blocked'),
                         'bad [media omitted] blocked')
        self.assertEqual(diagnostic.token_usage({'prompt_tokens': 8, 'debug': 'data:video/jpeg;base64,SECRET',
                                                'completion_tokens_details': {'reasoning_tokens': 1, 'debug': 'SECRET'}}),
                         {'prompt_tokens': 8, 'completion_tokens_details': {'reasoning_tokens': 1}})

    @unittest.skipUnless(shutil.which('ffmpeg'), 'Existing local FFmpeg required for real synthetic decode test')
    def test_real_opposite_clips_decode_to_eight_jpegs_and_do_not_claim_native_mp4(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);run = root / 'run';window(run)
            fixture = root / 'fixtures'
            subprocess.run([shutil.which('python3'), str(ROOT / 'scripts/prepare_qwen_smoke_fixtures.py'), '--output', str(fixture)],
                           check=True, capture_output=True, timeout=30)
            calls = []
            def answer(content, timeout):
                calls.append(content)
                if 'video_url' in content[-1]:
                    url = content[-1]['video_url']['url']
                    self.assertTrue(url.startswith('data:video/jpeg;base64,'))
                    self.assertEqual(len(url.split(',')[1:]), 8)
                else:
                    self.assertEqual(len(content), 9)
                    self.assertTrue(all(item['image_url']['url'].startswith('data:image/jpeg;base64,') for item in content[1:]))
                expected = 'RED THEN BLUE' if len(calls) % 2 else 'BLUE THEN RED'
                return {'text': expected, 'finish_reason': 'stop', 'request_sha256': diagnostic.request_hash(content)}
            output = root / 'out.json'
            report = diagnostic.run_diagnostics(run, fixture / 'red-blue.mp4', output, chat_fn=answer)
            self.assertEqual(report['status'], 'completed', report)
            self.assertEqual(report['controls_passed'], 4)
            self.assertEqual(report['requests_sent'], 4)
            self.assertEqual(len(report['source_clips']), 2)
            self.assertTrue(all(len(clip['frames']) == 8 for clip in report['source_clips']))
            self.assertFalse(report['native_mp4_qualified'])
            self.assertFalse(report['native_mp4_decoding_exercised'])
            self.assertNotIn('base64,', output.read_text())
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)


if __name__ == '__main__':
    unittest.main()
