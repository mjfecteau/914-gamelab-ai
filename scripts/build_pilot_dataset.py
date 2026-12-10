import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamelab.pilot_dataset import build_pilot

p = argparse.ArgumentParser()
p.add_argument('--root', type=Path, default=Path('.'))
p.add_argument('--output', type=Path, required=True)
args = p.parse_args()
print(json.dumps(build_pilot(args.root, args.output), indent=2))
