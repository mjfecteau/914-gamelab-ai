import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamelab.pilot_evaluation import benchmark

p = argparse.ArgumentParser()
p.add_argument('--dataset', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
p.add_argument('--endpoint', default='http://127.0.0.1:8000/v1')
p.add_argument('--model', default='nvidia/Qwen3.8-27B-NVFP4')
p.add_argument('--execute', action='store_true')
p.add_argument('--max-cases', type=int, default=100)
a = p.parse_args()
r = benchmark(a.dataset, a.output, endpoint=a.endpoint, model=a.model, execute=a.execute, max_cases=a.max_cases)
print(json.dumps({k:v for k,v in r.items() if k != 'cases'}, indent=2))
raise SystemExit(2 if r['status'] == 'blocked_or_interrupted' else 0)
