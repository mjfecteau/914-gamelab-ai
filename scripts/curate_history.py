import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamelab.curation import catalog_sources, ingest_sessions

parser=argparse.ArgumentParser()
parser.add_argument("--sessions", type=Path)
parser.add_argument("--root", action="append", type=Path, required=True)
parser.add_argument("--output", type=Path, default=Path("knowledge/private"))
parser.add_argument("--limit", type=int, default=5000)
args=parser.parse_args()
catalog=catalog_sources(args.root,args.output/"source-catalog.json",args.limit)
print(json.dumps({"catalogued":len(catalog["entries"]),"skipped":len(catalog["skipped"])}))
if args.sessions:
    print(json.dumps(ingest_sessions(args.sessions,args.root,args.output/"historical-candidates.jsonl")))
