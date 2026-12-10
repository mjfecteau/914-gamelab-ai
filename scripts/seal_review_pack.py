"""Seal pending cases before tuning; this does not approve data or train models."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.holdout import seal_cases,verify_seal
p=argparse.ArgumentParser();p.add_argument('--queue',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--verify',action='store_true');p.add_argument('--expected-seal');args=p.parse_args()
if args.verify:result=verify_seal(args.output,args.expected_seal)
else:
 if not args.queue:p.error('--queue is required when sealing')
 result=seal_cases([json.loads(s) for s in args.queue.read_text(encoding='utf-8').splitlines() if s.strip()],args.output)
print(json.dumps(result,indent=2))
