"""Plan local evidence retention; requires an explicit list and operator execution.

No automatic deletion. Source projects, storage maps and historical originals are
never retention targets. Back up/report review must precede a future delete tool.
"""
import argparse
import json
import sys
import time
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('--runs',type=Path,default=Path('data/runs'))
p.add_argument('--days',type=int,default=30);args=p.parse_args()
cutoff=time.time()-args.days*86400;rows=[]
for root in args.runs.glob('*'):
    if root.is_dir() and not root.is_symlink() and root.stat().st_mtime<cutoff:
        rows.append({'run':root.name,'bytes':sum(f.stat().st_size for f in root.rglob('*') if f.is_file() and not f.is_symlink()),'action':'review_before_removal'})
print(json.dumps({'status':'plan_only_no_deletion','candidates':rows},indent=2))
