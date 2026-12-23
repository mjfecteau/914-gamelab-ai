"""Owner-operated Qwen baseline window; no persistent privilege or account change."""
from __future__ import annotations
import argparse,base64,csv,fcntl,hashlib,json,os,pwd,re,signal,socket,subprocess,time,uuid
from datetime import datetime,timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from . import qwen_readiness as q
from .capacity_window import SystemdUser,capacity_window,journal,service_names
from .native_state import verify_bundle,evaluate,deterministic_baseline

SEAL='3c6da8dd9bc090879f0785544b8c263657717ab31dec59ffc168b36927ca21bb'
ENDPOINT='http://127.0.0.1:8000/v1'
ERROR_BODY_BYTES=2048

class ChatResponseError(RuntimeError):
    def __init__(self,status,detail,*,body_truncated=False):
        self.http_status=status;self.detail=detail;self.body_truncated=body_truncated
        super().__init__('Chat completion HTTP '+str(status)+': '+detail)

def http_error_detail(error,content):
    """Keep a bounded server explanation without echoing request text/media."""
    try:raw=error.read(ERROR_BODY_BYTES+1)
    finally:error.close()
    truncated=len(raw)>ERROR_BODY_BYTES;detail=raw[:ERROR_BODY_BYTES].decode('utf-8',errors='replace')
    try:
        parsed=json.loads(detail)
        value=parsed.get('error',parsed.get('detail',parsed)) if isinstance(parsed,dict) else parsed
        if isinstance(value,dict):value=value.get('message',value.get('detail'))
        if isinstance(value,list):value='; '.join(row['msg'] for row in value if isinstance(row,dict) and isinstance(row.get('msg'),str))
        detail=value if isinstance(value,str) and value else 'Server returned JSON without a readable error message'
    except ValueError:pass
    texts=[content] if isinstance(content,str) else [row.get('text') for row in content if isinstance(row,dict) and isinstance(row.get('text'),str)]
    for text in sorted(texts,key=len,reverse=True):
        if text:
            detail=detail.replace(text,'[request text omitted]').replace(json.dumps(text)[1:-1],'[request text omitted]')
    detail=re.sub(r'data:[^\s\"\'<>]+','[media omitted]',detail,flags=re.I)
    detail=' '.join(detail.split()) or 'Empty error response'
    truncated=truncated or len(detail)>ERROR_BODY_BYTES
    if truncated:detail=detail[:ERROR_BODY_BYTES-len(' [truncated]')]+' [truncated]'
    return detail,truncated

def load_plan(path,expected_sha):
    raw=path.read_bytes()
    if not re.fullmatch('[a-f0-9]{64}',expected_sha) or hashlib.sha256(raw).hexdigest()!=expected_sha:raise ValueError('Service plan checksum changed')
    plan=json.loads(raw);plan['services']=service_names(plan['services'])
    if plan.get('model')!=q.MODEL or plan.get('temporary_pause_approved') is not True:raise ValueError('Plan lacks approval for this exact model window')
    return plan

def docker(args,*,timeout=120):
    prefix=['docker']
    return subprocess.run(prefix+args,capture_output=True,text=True,check=True,timeout=timeout).stdout

def models(timeout=3):
    with urlopen(ENDPOINT+'/models',timeout=timeout) as response:return json.loads(response.read(1000000))

def chat(content,*,timeout=120):
    body={'model':q.MODEL,'messages':[{'role':'user','content':content}], 'temperature':0,'seed':914,'max_tokens':128,
          'chat_template_kwargs':{'enable_thinking':False},'stream':False}
    request=Request(ENDPOINT+'/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'},method='POST')
    start=time.monotonic()
    try:
        with urlopen(request,timeout=timeout) as response:reply=json.loads(response.read(2000000))
    except HTTPError as exc:
        detail,truncated=http_error_detail(exc,content)
        raise ChatResponseError(exc.code,detail,body_truncated=truncated) from exc
    if reply.get('model')!=q.MODEL:raise ValueError('Response came from another model')
    choice=reply['choices'][0]
    return {'latency_seconds':time.monotonic()-start,'finish_reason':choice.get('finish_reason'),
            'text':choice['message'].get('content'),'usage':reply.get('usage'),'request_sha256':hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()}

def data_url(path:Path,mime):
    if path.is_symlink() or path.stat().st_size>10_000_000:raise ValueError('Oversized or symlink smoke-test input')
    return 'data:'+mime+';base64,'+base64.b64encode(path.read_bytes()).decode()

def smoke_tests(image:Path,video:Path,*,progress=None,continue_on_error=False):
    """Synthetic opposite-color controls; native video decoding is exercised."""
    checks=[]
    report={'scope':'Five synthetic transport/content smoke tests with opposite-color controls; not game QA or full video accuracy','checks':checks,'passed':False,'completed':False,'failure':None,'failures':[],'audio_tested':False}
    def emit():
        if progress is not None:progress({**report,'checks':[dict(row) for row in checks],'failures':[dict(row) for row in report['failures']]})
    def control(kind,fixture,request,expected,*,uppercase=False):
        try:
            reply=chat(request())
            reply['pass']=reply['finish_reason']=='stop' and (reply['text'].strip().upper() if uppercase else reply['text'].strip())==expected
            reply['kind']=kind
            if fixture is not None:reply['fixture']=fixture
            checks.append(reply);emit()
        except Exception as exc:
            failure={'kind':kind,'error_type':type(exc).__name__,'message':str(exc)[:ERROR_BODY_BYTES+100]}
            if fixture is not None:failure['fixture']=fixture
            if isinstance(exc,ChatResponseError):failure.update(http_status=exc.http_status,body_truncated=exc.body_truncated)
            if report['failure'] is None:report['failure']=failure
            report['failures'].append(failure)
            if continue_on_error:checks.append({'kind':kind,**({'fixture':fixture} if fixture is not None else {}),'pass':False,'error':failure})
            emit()
            if not continue_on_error:raise
    emit()
    control('text',None,lambda:'Return only the number 914.','914')
    for path,expected in [(image,'RED'),(image.with_name('blue.png'),'BLUE')]:
        control('image',path.name,lambda:[{'type':'text','text':'Name the dominant background color. Answer only RED or BLUE.'},
                    {'type':'image_url','image_url':{'url':data_url(path,'image/png')}}],expected,uppercase=True)
    for path,expected in [(video,'RED THEN BLUE'),(video.with_name('blue-red.mp4'),'BLUE THEN RED')]:
        control('video',path.name,lambda:[{'type':'text','text':'Name the background colors in chronological order. Answer only RED THEN BLUE or BLUE THEN RED.'},
                    {'type':'video_url','video_url':{'url':data_url(path,'video/mp4')}}],expected,uppercase=True)
    report.update(passed=all(c['pass'] for c in checks),completed=True);emit();return report

def stop_owned_container(name,window_id):
    try:
        metadata=json.loads(docker(['inspect',name],timeout=15))[0]
    except subprocess.CalledProcessError as exc:
        if 'No such object' in (exc.stderr or '') or 'No such container' in (exc.stderr or ''):return
        raise
    if metadata.get('Config',{}).get('Labels',{}).get('914labs.gamelab.window')!=window_id:
        raise RuntimeError('Refuse to stop a container outside this window')
    if metadata.get('State',{}).get('Running'):
        try:docker(['stop','--time','30',name],timeout=45)
        except subprocess.CalledProcessError as exc:
            if 'No such container' not in (exc.stderr or ''):raise

def resource_sample(container_id,name,phase):
    sample={'utc':datetime.now(timezone.utc).isoformat(),'phase':phase,'gpu_memory_bytes':None,'gpu_processes':[],
            'scope':'Sampled NVIDIA per-process reported device memory; not a CUDA allocator lifetime peak or complete unified-memory accounting.'}
    mem={line.split(':',1)[0]:int(line.split()[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith(('MemAvailable:','SwapFree:'))}
    sample['host_memory_bytes']=mem
    report=q.run(['nvidia-smi','--query-compute-apps=pid,used_memory','--format=csv,noheader,nounits'])
    if report.get('exit_code')==0:
        for row in csv.reader(report['stdout'].splitlines()):
            if len(row)!=2 or not row[0].strip().isdigit():continue
            pid=int(row[0].strip())
            try:owned=container_id in Path('/proc',str(pid),'cgroup').read_text()
            except OSError:owned=False
            if owned:
                value=row[1].strip();sample['gpu_processes'].append({'pid':pid,'nvidia_reported_bytes':int(float(value)*1024**2) if value.replace('.','',1).isdigit() else None})
        if sample['gpu_processes'] and all(r['nvidia_reported_bytes'] is not None for r in sample['gpu_processes']):
            sample['gpu_memory_bytes']=sum(r['nvidia_reported_bytes'] for r in sample['gpu_processes'])
    try:sample['docker_cgroup_stats']=json.loads(docker(['stats','--no-stream','--format','{{json .}}',name],timeout=15))
    except Exception as exc:sample['docker_stats_error']=type(exc).__name__
    return sample

def wait_for_model(container,*,seconds=1200):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        state=json.loads(docker(['inspect',container,'--format','{{json .State}}'],timeout=10))
        if not state.get('Running'):raise RuntimeError('Qwen container stopped before readiness')
        try:
            if q.MODEL in [row['id'] for row in models().get('data',[])]:return
        except (OSError,ValueError,KeyError):pass
        time.sleep(2)
    raise TimeoutError('Qwen startup did not finish within the bounded window')

def _run_window(weights:Path,bundle:Path,image:Path,video:Path,output:Path,*,approved=False,owner=None,services=(),benchmark_text_with_partial_modalities=False,post_baseline_hold_seconds=0):
    if not approved:raise PermissionError('Owner approval is required before pausing the named services')
    if os.geteuid()!=0 or not owner or owner.pw_uid==0:raise PermissionError('Run the reviewed operator in your own terminal with sudo; a non-root SUDO_USER is required')
    services=service_names(services)
    manager=SystemdUser(['runuser','-u',owner.pw_name,'--','env','XDG_RUNTIME_DIR=/run/user/'+str(owner.pw_uid),'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/'+str(owner.pw_uid)+'/bus'])
    # Verify all inputs before container installation or any service interruption.
    verify_bundle(bundle,SEAL)
    for p,mime in [(image,'image/png'),(image.with_name('blue.png'),'image/png'),(video,'video/mp4'),(video.with_name('blue-red.mp4'),'video/mp4')]:data_url(p,mime)
    if output.exists():raise FileExistsError('Preserve previous attempts')
    output.mkdir(parents=True,mode=0o700);os.chown(output,owner.pw_uid,owner.pw_gid)
    result={'created_utc':datetime.now(timezone.utc).isoformat(),'model':q.MODEL,'revision':q.REVISION,'image':q.IMAGE,
            'phase':'verifying_weights','inference_started':False,'training_performed':False,'gpu_memory_bytes':None,
            'service_pause_approved':True,'status':'incomplete','error':None,
            'benchmark_text_with_partial_modalities':benchmark_text_with_partial_modalities,'post_baseline_hold_seconds':post_baseline_hold_seconds}
    record=output/'window-result.json';journal(record,result);container=None;window_id=uuid.uuid4().hex;name='gamelab-qwen-'+window_id
    try:
        # Staging is a separate, unprivileged step. Never hold an authenticated
        # operator open waiting for a receipt that may belong to a dead stager.
        result['checkpoint_verified']=q.verify_checkpoint(weights,q.REVISION)
        result['phase']='preparing_image';journal(record,result)
        result['host_before_prepare']=q.snapshot()
        admission=[b for b in q.blockers(result['host_before_prepare']) if b!='insufficient_available_unified_memory']
        if admission:raise RuntimeError('Preparation admission blocked: '+', '.join(admission))
        try:docker(['image','inspect',q.IMAGE],timeout=10)
        except subprocess.CalledProcessError:docker(['pull',q.IMAGE],timeout=2400)
        metadata=json.loads(docker(['image','inspect',q.IMAGE],timeout=15))[0]
        if metadata.get('Os')!='linux' or metadata.get('Architecture')!='arm64':raise ValueError('Installed image is not Linux ARM64')
        result['image_inspected']={k:metadata.get(k) for k in ['Id','Os','Architecture','RepoDigests']}
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',8000))
        # Verify the hard runtime wrapper before pausing any application.
        docker(['run','--rm','--network','none','--memory','64m','--cpus','1','--cap-drop','ALL','--entrypoint','/usr/bin/timeout',q.IMAGE,'--version'],timeout=30)
        result['container_stopped']=True
        with capacity_window(output/'service-window.json',approved=True,services=services,manager=manager,safe_to_restore=lambda:result['container_stopped']):
            result['phase']='services_paused';journal(record,result)
            try:
                # Freeing allocations can lag a graceful service stop.
                deadline=time.monotonic()+60
                while True:
                    preflight=q.qualify(weights,use_sudo=False)
                    if 'insufficient_available_unified_memory' not in preflight['blockers'] or time.monotonic()>=deadline:break
                    time.sleep(2)
                (output/'preflight.json').write_text(json.dumps(preflight,indent=2)+'\n')
                if preflight['blockers']:raise RuntimeError('Preflight blocked: '+', '.join(preflight['blockers']))
                # qualify verified the exact weights. Recheck volatile admission immediately.
                result['launch_admission_state']=q.snapshot()
                result['launch_admission_blockers']=q.blockers(result['launch_admission_state'])
                journal(record,result)
                if result['launch_admission_blockers']:raise RuntimeError('Capacity changed before container launch: '+', '.join(result['launch_admission_blockers']))
                command=q.docker_command(weights,use_sudo=False);position=command.index('run')+1
                command[position:position]=['--detach','--label','914labs.gamelab.window='+window_id];command[command.index('--name')+1]=name
                command[command.index('--entrypoint')+1]='/usr/bin/timeout'
                image_position=command.index(q.IMAGE)
                command[image_position+1:image_position+1]=['--signal=TERM','--kill-after=20s','2700','vllm']
                container=name;result['container_stopped']=False;result['container_name']=name;result['inference_launch_attempted']=True;journal(record,result)
                launched=subprocess.run(command,capture_output=True,text=True,check=True,timeout=60).stdout.strip()
                if not re.fullmatch('[a-f0-9]{64}',launched):raise ValueError('Unexpected container identity')
                result['container']=launched;result['container_stopped']=False;result['phase']='starting_model';result['inference_started']=True;journal(record,result)
                wait_for_model(container)
                result['resource_samples']=[resource_sample(launched,name,'ready')]
                result['phase']='smoke_tests';journal(record,result)
                def smoke_progress(report):
                    journal(output/'smoke-tests.json',report)
                    result['smoke_checks_completed']=len(report['checks'])
                    if report.get('failure'):result['smoke_failure']=report['failure']
                    journal(record,result)
                smoke=smoke_tests(image,video,progress=smoke_progress,continue_on_error=benchmark_text_with_partial_modalities);journal(output/'smoke-tests.json',smoke)
                result['resource_samples'].append(resource_sample(launched,name,'after_smoke'))
                result['modality_smoke_passed']=smoke['passed']
                result['text_control_passed']=any(row.get('kind')=='text' and row.get('pass') is True for row in smoke.get('checks',[]))
                if benchmark_text_with_partial_modalities and not result['text_control_passed']:
                    result['multimodal_qualified']=False
                    raise RuntimeError('Text control failed; partial-modality mode cannot run the QA baseline')
                if not smoke['passed']:
                    result['multimodal_qualified']=False
                    if not benchmark_text_with_partial_modalities:raise RuntimeError('A synthetic modality smoke test failed; no QA baseline ran')
                    result['baseline_scope']='Text telemetry only; modality smoke suite contains failures.'
                result['phase']='baseline';journal(record,result)
                baseline=evaluate(bundle,output/'native-state-run',expected_seal=SEAL,endpoint=ENDPOINT,model=q.MODEL,timeout=120,max_seconds=900,request_profile='vllm_qwen_nonthinking_v1')
                (output/'deterministic.json').write_text(json.dumps(deterministic_baseline(bundle,SEAL),indent=2)+'\n')
                result['resource_samples'].append(resource_sample(launched,name,'after_baseline'))
                known=[r['gpu_memory_bytes'] for r in result['resource_samples'] if r['gpu_memory_bytes'] is not None]
                result['gpu_memory_bytes']=max(known) if known else None
                result['gpu_memory_scope']='Maximum of recorded NVIDIA per-process samples; not a lifetime allocation peak.'
                result['baseline_status']=baseline['status'];result['metrics']=baseline['metrics']
                complete=baseline['error'] is None and (baseline.get('metrics') or {}).get('cases')==18
                result['status']=('completed' if smoke['passed'] else 'completed_with_modality_failures') if complete else 'incomplete'
                if post_baseline_hold_seconds:
                    result['phase']='post_baseline_diagnostics';result['post_baseline_hold_completed']=False
                    result['post_baseline_diagnostics_excluded_from_benchmark_metrics']=True;journal(record,result)
                    time.sleep(post_baseline_hold_seconds)
                    result['post_baseline_hold_completed']=True;journal(record,result)
            finally:
                if container:
                    try:(output/'container-logs.txt').write_text(docker(['logs','--tail','500',container],timeout=20))
                    except Exception as exc:result['container_log_error']=str(exc)[:200]
                    stop_owned_container(container,window_id)
                    result['container_stopped']=True
    except Exception as exc:
        result['failure_phase']=result['phase'];result['error']={'type':type(exc).__name__,'message':str(exc)[:400],'phase':result['phase']};result['status']='incomplete'
    finally:
        known=[r['gpu_memory_bytes'] for r in result.get('resource_samples',[]) if r.get('gpu_memory_bytes') is not None]
        if known:
            result['gpu_memory_bytes']=max(known)
            result['gpu_memory_scope']='Maximum of recorded NVIDIA per-process samples; not a lifetime allocation peak.'
        result['phase']='finished';journal(record,result)
        for p in [output,*output.rglob('*')]:
            if not p.is_symlink():os.chown(p,owner.pw_uid,owner.pw_gid)
    return result

def run_window(weights:Path,bundle:Path,image:Path,video:Path,output:Path,*,approved=False,owner=None,services=(),benchmark_text_with_partial_modalities=False,post_baseline_hold_seconds=0):
    if not isinstance(post_baseline_hold_seconds,int) or not 0<=post_baseline_hold_seconds<=300:raise ValueError('Post-baseline diagnostic hold must be between zero and 300 seconds')
    if not approved or os.geteuid()!=0 or owner is None or owner.pw_uid==0:
        raise PermissionError('Approved owner terminal administrator authentication is required')
    with (weights/'.gamelab-window.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return _run_window(weights,bundle,image,video,output,approved=approved,owner=owner,services=services,benchmark_text_with_partial_modalities=benchmark_text_with_partial_modalities,post_baseline_hold_seconds=post_baseline_hold_seconds)

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser();parser.add_argument('--weights',type=Path,required=True);parser.add_argument('--bundle',type=Path,required=True)
    parser.add_argument('--image-fixture',type=Path,required=True);parser.add_argument('--video-fixture',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--execute',action='store_true');parser.add_argument('--confirm-service-pause',action='store_true');parser.add_argument('--service-plan',type=Path,required=True);parser.add_argument('--expected-plan-sha256',required=True)
    parser.add_argument('--benchmark-text-with-partial-modalities',action='store_true');parser.add_argument('--post-baseline-hold-seconds',type=int,default=0);args=parser.parse_args()
    if not 0<=args.post_baseline_hold_seconds<=300:parser.error('Post-baseline diagnostic hold must be between zero and 300 seconds')
    plan=load_plan(args.service_plan,args.expected_plan_sha256)
    if not args.execute:
        print(json.dumps({'mode':'plan_only','services':plan['services'],'model':q.MODEL,'image':q.IMAGE,'service_changes':False,'requires_complete_weights':True,'requires_owner_terminal_admin_authentication':True,'persistent_privilege_changes':False,'benchmark_text_with_partial_modalities':args.benchmark_text_with_partial_modalities,'post_baseline_hold_seconds':args.post_baseline_hold_seconds},indent=2));return
    def interrupted(signum,frame):raise InterruptedError('Window interrupted; restoring the recorded services')
    for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]:signal.signal(sig,interrupted)
    owner_name=os.environ.get('SUDO_USER');owner=pwd.getpwnam(owner_name) if owner_name and owner_name!='root' else None
    if owner is not None and owner.pw_uid!=plan.get('owner_uid'):raise PermissionError('The service plan belongs to another owner')
    value=run_window(args.weights,args.bundle,args.image_fixture,args.video_fixture,args.output,approved=args.confirm_service_pause,owner=owner,services=plan['services'],benchmark_text_with_partial_modalities=args.benchmark_text_with_partial_modalities,post_baseline_hold_seconds=args.post_baseline_hold_seconds)
    print(json.dumps(value,indent=2))
    if value.get('error') or value['status']!='completed':raise SystemExit(2)

if __name__=='__main__':main()
