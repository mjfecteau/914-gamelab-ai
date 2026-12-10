"""Create a private, provenance-preserving correction audit; leave original sources in place."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamelab.correction_audit import run_audit

parser = argparse.ArgumentParser()
parser.add_argument('--sessions', type=Path, required=True)
parser.add_argument('--root', type=Path, action='append', required=True)
parser.add_argument('--inventory', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--session-file', type=Path, action='append', help='Limit to specific plain or zstd session files')
parser.add_argument('--include-latern-software', action='store_true', help='Include software feedback while omitting operational assistant payloads')
args = parser.parse_args()
print(json.dumps(run_audit(args.sessions, args.root, args.inventory, args.output,
                           include_latern=args.include_latern_software, session_paths=args.session_file), indent=2))
