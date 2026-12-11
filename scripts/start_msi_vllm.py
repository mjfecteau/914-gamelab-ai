"""Prepare or explicitly start the pinned primary Qwen model on MSI."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.qwen_readiness import REVISION,IMAGE,qualify,execute,docker_command

def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true')
    p.add_argument('--image',default=IMAGE);p.add_argument('--revision',default=REVISION)
    p.add_argument('--weights',type=Path,default=Path.home()/'Models/GameLab/Qwen3.8-27B-NVFP4'/REVISION)
    p.add_argument('--docker-use-sudo',action='store_true',help='Use existing noninteractive sudo only; never requests or stores a password')
    p.add_argument('--output',type=Path);args=p.parse_args()
    if args.output and args.output.exists():raise FileExistsError('Preserve previous qualification receipts')
    receipt=qualify(args.weights,args.revision,args.image,use_sudo=args.docker_use_sudo)
    if args.weights.is_dir():receipt['candidate_docker_command']=docker_command(args.weights,args.image,use_sudo=args.docker_use_sudo)
    if args.output:args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2))
    if args.execute:execute(args.weights,args.revision,args.image,use_sudo=args.docker_use_sudo)

if __name__=='__main__':main()
