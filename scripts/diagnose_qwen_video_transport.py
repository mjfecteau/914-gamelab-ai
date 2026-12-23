"""Bounded supplemental diagnostics for client-decoded synthetic video.

This never alters primary QA requests or metrics. JPEG-sequence video and
ordered images do not establish native MP4 decoding support.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import signal
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gamelab import qwen_readiness as q
from gamelab.qwen_window import ChatResponseError, chat

MAX_SECONDS = 180
REQUEST_TIMEOUT = 30
FRAME_COUNT = 8
PROFILE = {'model': q.MODEL, 'temperature': 0, 'seed': 914, 'max_tokens': 128,
           'chat_template_kwargs': {'enable_thinking': False}, 'stream': False}
TRANSPORTS = ('client_decoded_video_jpeg_sequence', 'client_decoded_ordered_image_frames')
QUESTION = 'Name the background colors in chronological order. Answer only RED THEN BLUE or BLUE THEN RED.'
REFERENCE = 'https://docs.vllm.ai/en/stable/features/multimodal_inputs/'


class WindowGuardError(RuntimeError):
    pass


class DiagnosticDeadline(RuntimeError):
    pass


def utc():
    return datetime.now(timezone.utc).isoformat()


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise DiagnosticDeadline('Supplemental diagnostic deadline exhausted')
    return seconds


@contextmanager
def wall_bound(seconds):
    """POSIX CLI wall bound, preserving any enclosing diagnostic deadline."""
    if not hasattr(signal, 'setitimer'):
        raise RuntimeError('This bounded diagnostic requires a POSIX host')
    previous_handler = signal.getsignal(signal.SIGALRM)
    previous_delay, previous_interval = signal.getitimer(signal.ITIMER_REAL)
    start = time.monotonic()
    def expired(signum, frame):
        raise DiagnosticDeadline('Supplemental request or execution wall-time limit reached')
    effective = min(seconds, previous_delay) if previous_delay > 0 else seconds
    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, effective)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        if previous_delay > 0:
            signal.setitimer(signal.ITIMER_REAL, max(0.000001, previous_delay - (time.monotonic() - start)), previous_interval)


def safe_text(value, limit=2200):
    return re.sub(r'data:[^\s\"\'<>]+', '[media omitted]', str(value), flags=re.I)[:limit]


def token_usage(value):
    """Retain token counters only, never arbitrary server debug/media fields."""
    if not isinstance(value, dict):
        return None
    result = {}
    for key in ['prompt_tokens', 'completion_tokens', 'total_tokens']:
        if type(value.get(key)) is int and value[key] >= 0:
            result[key] = value[key]
    for key in ['prompt_tokens_details', 'completion_tokens_details']:
        detail = value.get(key)
        if isinstance(detail, dict):
            result[key] = {name: count for name, count in detail.items()
                           if name in {'cached_tokens', 'audio_tokens', 'reasoning_tokens',
                                       'accepted_prediction_tokens', 'rejected_prediction_tokens'}
                           and type(count) is int and count >= 0}
    return result


def guard_window(run_dir):
    path = Path(run_dir) / 'window-result.json'
    if path.is_symlink() or not path.is_file():
        raise WindowGuardError('A regular live window receipt is required')
    try:
        with path.open('rb') as source:
            raw = source.read(1_000_001)
        if len(raw) > 1_000_000:
            raise WindowGuardError('Window receipt is oversized')
        value = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise WindowGuardError('Window receipt is unreadable or malformed') from exc
    if not isinstance(value, dict) or value.get('model') != q.MODEL or value.get('revision') != q.REVISION:
        raise WindowGuardError('Window model or revision differs from the pinned primary model')
    if value.get('phase') != 'post_baseline_diagnostics' or value.get('post_baseline_hold_completed') is not False:
        raise WindowGuardError('The operator is not in its explicit post-baseline diagnostic hold')
    if value.get('post_baseline_diagnostics_excluded_from_benchmark_metrics') is not True:
        raise WindowGuardError('Supplemental diagnostics must be excluded from primary metrics')
    metrics = value.get('metrics')
    if not isinstance(metrics, dict) or metrics.get('cases') != 18:
        raise WindowGuardError('All 18 primary QA cases must have recorded metrics first')
    if value.get('status') not in {'completed', 'completed_with_modality_failures'}:
        raise WindowGuardError('Primary QA execution did not complete')
    if value.get('inference_started') is not True or value.get('container_stopped') is not False:
        raise WindowGuardError('The window model must still be running')
    return {'phase': value['phase'], 'primary_qa_cases': metrics['cases'],
            'metrics_sha256': hashlib.sha256(json.dumps(metrics, sort_keys=True).encode()).hexdigest(),
            'receipt_sha256': hashlib.sha256(raw).hexdigest()}


def ffmpeg_version(deadline):
    executable = shutil.which('ffmpeg')
    if not executable:
        raise RuntimeError('Existing FFmpeg is required; this diagnostic installs nothing')
    result = subprocess.run([executable, '-version'], capture_output=True, text=True,
                            check=True, timeout=min(5, remaining(deadline)))
    return executable, result.stdout.splitlines()[0]


def decode_fixture(path, first_color, executable, deadline):
    """Decode only eight 128px JPEG controls inside a private temporary directory."""
    from PIL import Image, ImageStat
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 10_000_000:
        raise ValueError('Synthetic source must be a regular nonsymlink clip below 10 MB')
    clip = {'fixture': path.name, 'bytes': path.stat().st_size,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'frame_count': FRAME_COUNT,
            'fps': 4, 'frame_size': [128, 128], 'frame_format': 'JPEG', 'frames': []}
    frames = []
    with tempfile.TemporaryDirectory(prefix='gamelab-video-transport-') as directory:
        target = Path(directory) / 'frame-%02d.jpg'
        command = [executable, '-nostdin', '-hide_banner', '-loglevel', 'error', '-i', str(path),
                   '-an', '-vf', 'fps=4,scale=128:128', '-frames:v', str(FRAME_COUNT),
                   '-q:v', '2', str(target)]
        subprocess.run(command, capture_output=True, check=True,
                       timeout=min(20, remaining(deadline)))
        files = sorted(Path(directory).glob('frame-*.jpg'))
        if len(files) != FRAME_COUNT:
            raise ValueError('Synthetic clip must provide exactly eight sampled frames')
        for index, frame in enumerate(files):
            raw = frame.read_bytes()
            with Image.open(frame) as image:
                image.load()
                if image.format != 'JPEG' or image.size != (128, 128):
                    raise ValueError('Decoded frame is not a 128x128 JPEG')
                red, green, blue = ImageStat.Stat(image.convert('RGB')).mean
            actual = 'RED' if red > 200 and green < 50 and blue < 50 else 'BLUE' if blue > 200 and red < 50 and green < 50 else None
            expected = first_color if index < FRAME_COUNT // 2 else ('BLUE' if first_color == 'RED' else 'RED')
            if actual != expected:
                raise ValueError('Decoded fixture colors do not match the opposite-order control')
            clip['frames'].append({'index': index, 'sha256': hashlib.sha256(raw).hexdigest(),
                                   'bytes': len(raw), 'verified_control_color': actual})
            frames.append(raw)
    return clip, frames


def content_for(transport, frames):
    encoded = [base64.b64encode(frame).decode('ascii') for frame in frames]
    if transport == TRANSPORTS[0]:
        return [{'type': 'text', 'text': QUESTION},
                {'type': 'video_url', 'video_url': {'url': 'data:video/jpeg;base64,' + ','.join(encoded)}}]
    if transport == TRANSPORTS[1]:
        text = 'These are eight frames from one video, provided in chronological order. ' + QUESTION
        return [{'type': 'text', 'text': text}, *[
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + frame}}
            for frame in encoded]]
    raise ValueError('Unknown diagnostic transport')


def request_hash(content):
    body = {**PROFILE, 'messages': [{'role': 'user', 'content': content}]}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def persist(path, report):
    descriptor, name = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w') as destination:
            json.dump(report, destination, indent=2)
            destination.write('\n')
            destination.flush()
            os.fsync(destination.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def run_diagnostics(run_dir, video_fixture, output, *, transport='both', max_seconds=MAX_SECONDS, chat_fn=None):
    if not isinstance(max_seconds, (int, float)) or not 0 < max_seconds <= MAX_SECONDS:
        raise ValueError('Diagnostic wall-time budget must be positive and at most 180 seconds')
    if transport not in {'both', 'video-jpeg', 'ordered-images'}:
        raise ValueError('Unknown transport selection')
    video_fixture, output = Path(video_fixture), Path(output)
    if video_fixture.name != 'red-blue.mp4':
        raise ValueError('Use the synthetic red-blue.mp4 fixture and its blue-red.mp4 sibling')
    deadline = time.monotonic() + max_seconds
    guard_window(run_dir)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(descriptor)
    report = {'schema': 1, 'started_utc': utc(), 'status': 'preparing', 'model': q.MODEL,
              'revision': q.REVISION, 'request_profile': PROFILE, 'max_seconds': max_seconds,
              'per_request_timeout_seconds': REQUEST_TIMEOUT, 'source_clips': [], 'attempts': [],
              'scope': 'Supplemental synthetic client-decoded video transport controls; excluded from primary QA metrics.',
              'native_mp4_qualified': False, 'native_mp4_decoding_exercised': False,
              'audio_tested': False, 'protocol_reference': REFERENCE}
    persist(output, report)
    call = chat_fn or chat
    selected = TRANSPORTS if transport == 'both' else (TRANSPORTS[0] if transport == 'video-jpeg' else TRANSPORTS[1],)
    try:
        executable, version = ffmpeg_version(deadline)
        report['ffmpeg_version'] = version
        report['decode_profile'] = {'fps': 4, 'max_frames': FRAME_COUNT, 'size': [128, 128],
                                    'frame_format': 'JPEG', 'audio_discarded': True,
                                    'temporary_frames_private_and_removed': True}
        controls = []
        for path, first, expected in [(video_fixture, 'RED', 'RED THEN BLUE'),
                                      (video_fixture.with_name('blue-red.mp4'), 'BLUE', 'BLUE THEN RED')]:
            clip, frames = decode_fixture(path, first, executable, deadline)
            report['source_clips'].append(clip)
            controls.append((clip, frames, expected))
            persist(output, report)
        report['status'] = 'running'
        for profile in selected:
            for clip, frames, expected in controls:
                content = content_for(profile, frames)
                attempt = {'transport': profile, 'fixture': clip['fixture'], 'source_sha256': clip['sha256'],
                           'expected': expected, 'request_sha256': request_hash(content),
                           'request_sent': False, 'status': 'guard_check', 'pass': False}
                report['attempts'].append(attempt)
                try:
                    timeout = min(REQUEST_TIMEOUT, remaining(deadline))
                    attempt['window_guard'] = guard_window(run_dir)  # before every request
                    remaining(deadline)
                except (WindowGuardError, DiagnosticDeadline) as exc:
                    attempt.update(status='blocked_no_request', error={'type': type(exc).__name__, 'message': str(exc)})
                    report['status'] = 'stopped_guard_or_deadline'
                    persist(output, report)
                    return report
                attempt.update(request_sent=True, status='request_started', started_utc=utc(), timeout_seconds=timeout)
                persist(output, report)
                start = time.monotonic()
                try:
                    timeout = min(timeout, remaining(deadline))
                    attempt['timeout_seconds'] = timeout
                    with wall_bound(timeout):
                        reply = call(content, timeout=timeout)
                    safe_reply = {key: reply[key] for key in ['latency_seconds', 'finish_reason', 'text', 'usage', 'request_sha256'] if key in reply}
                    if 'text' in safe_reply:safe_reply['text'] = safe_text(safe_reply['text']) if isinstance(safe_reply['text'], str) else None
                    if 'usage' in safe_reply:safe_reply['usage'] = token_usage(safe_reply['usage'])
                    attempt.update(status='completed', response=safe_reply,
                                   pass_=reply.get('finish_reason') == 'stop' and isinstance(reply.get('text'), str) and reply['text'].strip().upper() == expected)
                    attempt['pass'] = attempt.pop('pass_')
                except Exception as exc:
                    error = {'type': type(exc).__name__, 'message': safe_text(exc)}
                    if isinstance(exc, ChatResponseError):
                        error.update(http_status=exc.http_status, body_truncated=exc.body_truncated)
                    attempt.update(status='error', error=error)
                attempt['observed_latency_seconds'] = time.monotonic() - start
                persist(output, report)
        report['status'] = 'completed' if all(row['pass'] for row in report['attempts']) else 'completed_with_failures'
    except Exception as exc:
        report['status'] = 'failed_before_or_between_requests'
        report['error'] = {'type': type(exc).__name__, 'message': safe_text(exc, 1000)}
    finally:
        report['finished_utc'] = utc()
        report['controls_passed'] = sum(row['pass'] for row in report['attempts'])
        report['requests_sent'] = sum(row['request_sent'] for row in report['attempts'])
        persist(output, report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True, type=Path)
    parser.add_argument('--video-fixture', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--transport', choices=['both', 'video-jpeg', 'ordered-images'], default='both')
    parser.add_argument('--max-seconds', type=float, default=MAX_SECONDS)
    parser.add_argument('--execute', action='store_true', help='Explicitly execute only within the guarded diagnostic hold')
    args = parser.parse_args(argv)
    if not 0 < args.max_seconds <= MAX_SECONDS:
        parser.error('--max-seconds must be positive and no greater than 180')
    if not args.execute:
        print(json.dumps({'mode': 'plan_only', 'requests_sent': 0, 'native_mp4_qualified': False,
                          'transports': TRANSPORTS, 'max_seconds': args.max_seconds}))
        return 0
    with wall_bound(args.max_seconds):
        report = run_diagnostics(args.run_dir, args.video_fixture, args.output,
                                 transport=args.transport, max_seconds=args.max_seconds)
    print(json.dumps({'status': report['status'], 'controls_passed': report['controls_passed'],
                      'requests_sent': report['requests_sent'], 'native_mp4_qualified': False}))
    return 0 if report['status'] == 'completed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
