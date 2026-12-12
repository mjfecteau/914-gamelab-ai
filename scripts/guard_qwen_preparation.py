"""Hold the explicitly approved service window through a separate root operator."""
import argparse,json,os,signal,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.capacity_window import capacity_window
from gamelab.qwen_window import load_plan

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--service-plan',type=Path,required=True);parser.add_argument('--expected-plan-sha256',required=True)
    parser.add_argument('--operator-result',type=Path,required=True);parser.add_argument('--state',type=Path,required=True);parser.add_argument('--max-seconds',type=int,default=10800);parser.add_argument('--execute',action='store_true');args=parser.parse_args()
    plan=load_plan(args.service_plan,args.expected_plan_sha256)
    if not 1<=args.max_seconds<=10800:parser.error('Bound the preparation window to at most three hours')
    if os.getuid()!=plan.get('owner_uid'):parser.error('Run the preparation controller as the approved service owner')
    def status():
        try:return json.loads(args.operator_result.read_text())
        except (OSError,ValueError):return {}
    def safe():
        value=status();return value.get('phase')=='finished' and (not value.get('inference_launch_attempted') or value.get('container_stopped') is True)
    if not args.execute:
        print(json.dumps({'mode':'plan_only','service_count':len(plan['services']),'services_changed':False}));return
    if not args.operator_result.is_file() or status().get('phase')=='finished':raise RuntimeError('Reconcile the owner operator before pausing services')
    def interrupted(signum,frame):raise InterruptedError('Preparation interrupted; reconcile the owner operator and saved states')
    for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]:signal.signal(sig,interrupted)
    with capacity_window(args.state,approved=True,services=plan['services'],safe_to_restore=safe):
        deadline=time.monotonic()+args.max_seconds
        while status().get('phase')!='finished':
            if time.monotonic()>=deadline:raise TimeoutError('Preparation time budget exhausted; reconcile before restoration')
            time.sleep(3)

if __name__=='__main__':main()
