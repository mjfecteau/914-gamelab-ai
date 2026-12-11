"""Build a private offline review worksheet from retained case JSONL files."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.owner_review import build_packet

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cases',type=Path,nargs='+',required=True)
    parser.add_argument('--bootstrap-css',type=Path,required=True)
    parser.add_argument('--media',type=Path,help='Optional private JSON containing a collections array')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();cases=[]
    for path in args.cases:
        cases.extend(json.loads(line) for line in path.read_text().splitlines() if line.strip())
    media=json.loads(args.media.read_text())['collections'] if args.media else None
    print(json.dumps(build_packet(cases,args.output,args.bootstrap_css,media),indent=2))

if __name__=='__main__':main()
