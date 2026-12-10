"""Create a new private review pack; never overwrite a previous review queue."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamelab.evidence_review import build_review_pack

parser = argparse.ArgumentParser()
parser.add_argument('--root', type=Path, default=Path('.'))
parser.add_argument('--output', type=Path)
parser.add_argument('--read-timeout', type=float, default=10, help='Per-file reader deadline in seconds (0.05–30)')
args = parser.parse_args()
if not .05 <= args.read_timeout <= 30: parser.error('--read-timeout must be between 0.05 and 30 seconds')
output = args.output or Path('outputs/dataset-review') / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
result = build_review_pack(args.root, output, args.read_timeout)
print(json.dumps({'output': str(output.resolve()), **result}, indent=2))
