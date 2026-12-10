"""Trace correction requests and source changes without treating prose as test evidence."""
from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from .curation import GAME_TERMS, local_bytes, redact
from .domain import now

CHANGE = re.compile(r"fix|bug|wrong|broken|still|issue|crash|stuck|remove|change|modify|improve|refin|look|robotic|jump|disappear|clip|camera|legs|death|feet|light|animat|more|less|add|make|need|want|smaller|larger|narrow|center|smooth|float|foot|horse|knight|pawn|queen|board|collision|boarding|score|menu|control|slow|fast|sound|traffic|test|review", re.I)
EXCLUDE = re.compile(r"force commander|military intelligence|court filing|divorce|immigration petition", re.I)
RESULT_WORDS = re.compile(r'\b(passed|failed|fixed|corrected|added|matched|found|verified|built|published|rejected|restored)\b', re.I)
UNRELATED_CONTEXT = re.compile(r'\b(?:lantern|latern|socmint|osint|flight activity|flight traffic|caller id|contact information)\b', re.I)
GAME_NAMES = {
    'Bangui Biker': re.compile(r'bangui.?biker|welcome to bangui', re.I),
    'Blood & Crown Chess': re.compile(r'blood.?crown|blood.?and.?crown|knightfall', re.I),
    'Crazy TukTuk': re.compile(r'crazy.?t[ou]kt[ou]k|crazy.?toktok', re.I),
    'Centrafrique: Seven Regions': re.compile(r'centrafrique|seven regions', re.I),
    'Fax Me Maybe': re.compile(r'fax machine|fax symbol|sendfax|fax app|fax.?me.?maybe', re.I),
    'Mango Mayhem': re.compile(r'mango mayhem', re.I),
    'Kingswood Chess': re.compile(r"king'?s.?wood.?chess|kingswood.?chess|swiftchess", re.I),
    'Crown and Castle': re.compile(r'crown and castle', re.I),
    '914 VPN': re.compile(r'914 vpn', re.I),
    'Build Bangui': re.compile(r'build bangui', re.I),
    'PaceTally': re.compile(r'pace.?tally|pace counter', re.I),
    'Moodbucks': re.compile(r'moodbucks|moonbucks', re.I),
    'Project Latern': re.compile(r'project latern|\blantern\b|\blatern\b', re.I),
    'Five Star Landscaping': re.compile(r'five-star-landscaping|five star landscaping', re.I),
}


@contextmanager
def session_stream(path):
    """Stream archives in place; never create expanded copies of chat history."""
    if path.name.endswith('.zst'):
        try:
            import zstandard
        except ImportError as exc:
            raise RuntimeError('zstandard is required for archived sessions') from exc
        with path.open('rb') as raw:
            with zstandard.ZstdDecompressor().stream_reader(raw) as decoded:
                with io.TextIOWrapper(decoded, encoding='utf-8', errors='replace') as text:
                    yield text
    else:
        with path.open(encoding='utf-8', errors='replace') as text:
            yield text


def game_name(text):
    matches = [(match.start(), name) for name, pattern in GAME_NAMES.items() if (match := pattern.search(text))]
    return min(matches)[1] if matches else None


def request_text(text):
    """Attachment text and injected environment instructions are not user requests."""
    request_marker = re.search(r'## My request(?: for Codex)?\s*:', text)
    if request_marker:
        text = text[request_marker.end():]
    elif text.lstrip().startswith(('# AGENTS', '<environment_context>', '<INSTRUCTIONS>', '<permissions', '<send_user_message_question_reply>', 'The following is the Codex agent history')):
        return ''
    text = re.sub(r'<image\b[^>]*>.*?</image>', '', text, flags=re.S)
    text = re.sub(r'<in-app-browser-context\b[^>]*>.*?</in-app-browser-context>', '', text, flags=re.S)
    return text.strip()


def message(item):
    q = item.get('payload', {})
    if item.get('type') == 'response_item' and q.get('type') == 'message':
        return q.get('role'), '\n'.join(c.get('text', '') for c in q.get('content', []) if isinstance(c, dict)), q.get('phase')
    if item.get('type') == 'event_msg' and q.get('type') in {'user_message', 'agent_message'}:
        return ('user' if q['type'] == 'user_message' else 'assistant'), q.get('message', ''), q.get('phase')
    return None, '', None


def large_user_item(raw):
    """Recover user text from image-heavy rows without decoding/copying image payloads."""
    header = raw[:4096]
    if not re.search(r'"role"\s*:\s*"user"|"type"\s*:\s*"user_message"', header):
        return None
    texts = []
    for match in re.finditer(r'"(?:text|message)"\s*:\s*("(?:[^"\\]|\\.)*")', raw):
        encoded = match.group(1)
        if len(encoded) > 256000:
            continue
        try:
            texts.append(json.loads(encoded))
        except ValueError:
            continue
    if not texts:
        return None
    return {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': '\n'.join(texts)}}


def scan_requests(session_root: Path, roots: list[Path], *, include_latern=False, session_paths=None):
    records, coverage = [], Counter()
    failures = []
    seen_sessions = set()
    paths = session_paths if session_paths is not None else [*session_root.rglob('*.jsonl'), *session_root.rglob('*.jsonl.zst')]
    for path in sorted(paths):
        if not local_bytes(path):
            coverage['unavailable_session_files'] += 1
            continue
        try:
            with session_stream(path) as stream:
                first = json.loads(stream.readline())
                cwd = first.get('payload', {}).get('cwd', '')
                if not any(cwd == str(r) or cwd.startswith(str(r) + '/') for r in roots):
                    continue
                if isinstance(first.get('payload', {}).get('source'), dict):
                    coverage['non_user_agent_sessions_excluded'] += 1
                    continue
                session_id = first.get('payload', {}).get('id')
                if session_id and session_id in seen_sessions:
                    coverage['duplicate_session_files_excluded'] += 1
                    continue
                if session_id:
                    seen_sessions.add(session_id)
                coverage['sessions_read'] += 1
                if path.name.endswith('.zst'):
                    coverage['compressed_sessions_read'] += 1
                default_game = game_name(cwd)
                if default_game == 'Project Latern' and not include_latern:
                    default_game = None
                current_game = default_game
                pending, seen = None, set()
                for line_no, raw in enumerate(stream, 2):
                    if len(raw) > 2_000_000:
                        item = large_user_item(raw)
                        if item is None:
                            coverage['oversize_lines_skipped'] += 1
                            continue
                        coverage['image_heavy_user_texts_recovered'] += 1
                    else:
                        try:
                            item = json.loads(raw)
                        except ValueError:
                            coverage['invalid_lines'] += 1
                            continue
                    role, text, phase = message(item)
                    if role == 'user':
                        text = request_text(text)
                        if not text:
                            continue
                        fingerprint = hashlib.sha256(text.encode()).hexdigest()
                        if fingerprint in seen:
                            coverage['duplicate_user_messages'] += 1
                            continue
                        seen.add(fingerprint)
                        # Any new real user turn ends the previous pairing, even when excluded.
                        pending = None
                        if EXCLUDE.search(text):
                            current_game = None
                            coverage['sensitive_turns_excluded'] += 1
                            continue
                        # A pasted infrastructure path is not a reliable project switch.
                        # Only use the prose before the first local/remote path as a switch hint.
                        prose = re.split(r'(?:/Users/|/home/|~/ai/|\n\s*#{1,6}\s)', text, maxsplit=1)[0]
                        explicit = game_name(prose)
                        if explicit == 'Project Latern' and not include_latern:
                            explicit = None
                        if UNRELATED_CONTEXT.search(prose) and not (include_latern and (explicit == 'Project Latern' or current_game == 'Project Latern')):
                            current_game = None
                            coverage['unrelated_context_turns_excluded'] += 1
                            continue
                        if explicit:
                            current_game = explicit
                        elif len(text) > 1200 and not GAME_TERMS.search(text):
                            # Mixed workspaces must not pull in long unrelated documents.
                            coverage['long_context_turns_excluded'] += 1
                            continue
                        if not current_game or not CHANGE.search(text):
                            coverage['non_correction_turns_skipped'] += 1
                            continue
                        key = hashlib.sha256((str(path) + ':' + str(line_no)).encode()).hexdigest()
                        pending = {
                            'id': key, 'project': current_game, 'request': redact(text[:12000]),
                            'project_assignment': 'machine_hint_pending_review',
                            'request_truncated': len(text) > 12000,
                            'source': str(path), 'line': line_no, 'cwd': cwd,
                            'timestamp': item.get('timestamp'),
                            'source_encoding': 'zstd_jsonl' if path.name.endswith('.zst') else 'jsonl',
                            'evidence_tier': 'user_request', 'result_claim': None, 'progress_claims': [],
                            'training_eligible': False, 'rights': 'needs_review',
                            'review_status': 'machine_triaged_not_human_approved',
                            'caution': 'A request establishes intent; neither a defect nor a successful fix is established.',
                        }
                        if current_game == 'Project Latern' and (len(text) > 900 or re.search(r'wagner|casualt|airstrike|leader|mercen|embuscade|INTSUM|source-linked excerpts', text, re.I)):
                            pending['request'] = '[Operational/source payload omitted; source locator retained for software review.]'
                            pending['operational_payload_omitted'] = True
                        records.append(pending)
                    elif role == 'assistant' and pending:
                        if EXCLUDE.search(text):
                            coverage['sensitive_claims_excluded'] += 1
                            pending = None
                            continue
                        claim = {
                            'text': redact(text[:16000]), 'line': line_no,
                            'truncated': len(text) > 16000, 'evidence_tier': 'assistant_claim',
                        }
                        if pending['project'] == 'Project Latern':
                            claim['text'] = '[Project Latern assistant payload omitted; consult source for software-change evidence.]'
                            claim['operational_payload_omitted'] = True
                        if phase in {'final', 'final_answer'}:
                            pending['result_claim'] = claim
                            pending = None
                        elif phase == 'commentary' and RESULT_WORDS.search(text):
                            if len(pending['progress_claims']) < 12:
                                pending['progress_claims'].append(claim)
                            else:
                                pending['progress_claims_truncated'] = True
        except (OSError, ValueError, RuntimeError) as exc:
            failures.append({'source': str(path), 'error': type(exc).__name__})
    coverage['request_candidates'] = len(records)
    coverage['requests_with_final_claim'] = sum(bool(r['result_claim']) for r in records)
    return records, {'counts': dict(coverage), 'failures': failures,
                     'limits': 'Selected project-root user sessions only. Heuristic relevance is not a full semantic review; brief feedback and excluded mixed-context turns can be missed.'}


def git_changes(inventories: list[Path]):
    rows, errors, seen = [], [], set()
    for path in inventories:
        doc = json.loads(path.read_text())
        root = doc.get('root')
        for commit in doc.get('commits', []):
            sha = commit['sha']
            if sha in seen:
                continue
            seen.add(sha)
            try:
                result = subprocess.run(['git', '-C', root, 'show', '--format=', '--name-only', sha], capture_output=True, text=True, timeout=8, check=True)
                names = [n for n in result.stdout.splitlines() if n]
                selected = [n for n in names if Path(n).suffix.lower() in {'.cs', '.py', '.js', '.ts', '.html', '.css', '.mjs', '.cjs', '.sh', '.yml', '.yaml'} and not any(x in Path(n).parts for x in ('node_modules', 'Library', 'Packages', 'vendor'))]
                patch = subprocess.run(['git', '-C', root, 'show', '--format=', '--no-ext-diff', '--no-renames', sha, '--', *selected], capture_output=True, text=True, timeout=8, check=True).stdout if selected else ''
                rows.append({**commit, 'root': root, 'changed_paths': names, 'selected_source_paths': selected,
                             'patch_sha256': hashlib.sha256(patch.encode()).hexdigest() if patch else None,
                             'patch_excerpt': redact(patch[:24000]), 'patch_truncated': len(patch) > 24000,
                             'evidence_tier': 'observed_git_change', 'runtime_verified': False,
                             'training_eligible': False, 'rights': 'needs_review'})
            except (subprocess.SubprocessError, OSError) as exc:
                errors.append({'sha': sha, 'root': root, 'error': type(exc).__name__})
    return rows, errors


def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows))


def run_audit(session_root: Path, roots: list[Path], inventory: Path, output: Path, *, include_latern=False, session_paths=None):
    output.mkdir(parents=True, exist_ok=False)
    requests, coverage = scan_requests(session_root, roots, include_latern=include_latern, session_paths=session_paths)
    changes, failures = git_changes(sorted(inventory.glob('*-commits.json')))
    write_jsonl(output / 'user-correction-candidates.jsonl', requests)
    write_jsonl(output / 'source-change-evidence.jsonl', changes)
    summary = {'created': now(), 'session_coverage': coverage,
               'requests_by_project': dict(Counter(r['project'] for r in requests)),
               'git_commits_read': len(changes), 'commits_with_selected_source_changes': sum(bool(r['selected_source_paths']) for r in changes),
               'git_read_failures': failures, 'training_examples_approved': 0,
               'policy': 'Source review only. No model training, automatic fix verification, rights approval, or train/test split assignment.'}
    (output / 'summary.json').write_text(json.dumps(summary, indent=2))
    return summary
