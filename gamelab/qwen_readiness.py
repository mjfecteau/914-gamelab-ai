"""Guarded preparation for the exact primary model; no implicit installation."""
from __future__ import annotations
import hashlib,json,platform,re,shutil,subprocess
from datetime import datetime,timezone
from pathlib import Path

MODEL='nvidia/Qwen3.8-27B-NVFP4'
REVISION='482ca0f3832238542f8f5295dde86b5f22711d80'
IMAGE='nvcr.io/nvidia/vllm@sha256:d661e4dc3972b9a3529f195fc404831e9e140863875b57a4e9013fac575f2ec9'
RECIPE='https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/models/qwen/qwen3.8-27b/dgx-spark/linux/vllm/128gb/nvfp4/recipe.yaml'
EXPECTED_FILES={'LICENSE': {'bytes': 11544, 'git_blob_sha1': 'f938136e3adacfd92be087f6e113b5d6d97f678f', 'sha256': None}, 'chat_template.jinja': {'bytes': 8952, 'git_blob_sha1': 'c0c686f9c38d70d179fb7b5f5aa7530bc913dda3', 'sha256': None}, 'config.json': {'bytes': 87506, 'git_blob_sha1': 'da0edbc058d6042ec194d2b2b32d387cd03aed89', 'sha256': None}, 'generation_config.json': {'bytes': 214, 'git_blob_sha1': 'a7aa1d4c0c810fe5ff734273172c674ef3200f54', 'sha256': None}, 'hf_quant_config.json': {'bytes': 53760, 'git_blob_sha1': '530c747d59149c638e581054ab39d0a961363d11', 'sha256': None}, 'merges.txt': {'bytes': 3353259, 'git_blob_sha1': 'a494e019ca1502219fd0128658b979e5f05ae8e8', 'sha256': None}, 'model-00001-of-00003.safetensors': {'bytes': 9965652544, 'git_blob_sha1': '65f8399f3e8af34149189e2f5b828b36ef967551', 'sha256': '7d0fd155118901373eb0fd13ed3aae68f95be747bc205be72ebc41739c25ee80'}, 'model-00002-of-00003.safetensors': {'bytes': 9985757064, 'git_blob_sha1': 'ec838b14fcd673c58b923998fe34b0dafa316e79', 'sha256': '98a7e9486baa860c792c9463a770cb9d017696bdd17606300a5b9334149f4c27'}, 'model-00003-of-00003.safetensors': {'bytes': 1970287672, 'git_blob_sha1': '62707a037daa37c0c4e80ac289cda7501134be9f', 'sha256': '0506ad35dc21469708e7813bd76c592cef08bd0317b4a1fe899745ebe2435271'}, 'model.safetensors.index.json': {'bytes': 214866, 'git_blob_sha1': '146d8eb292e9ffbfe4865b665069784720e57662', 'sha256': None}, 'preprocessor_config.json': {'bytes': 390, 'git_blob_sha1': '2ea84a437d448ff71b08df68fdd949d5cc4ebb64', 'sha256': None}, 'processor_config.json': {'bytes': 1191, 'git_blob_sha1': '33818c7f9e991ad735fd240209f4fa73e6c28c50', 'sha256': None}, 'tokenizer.json': {'bytes': 12809320, 'git_blob_sha1': '9328ce9c41e80f6dd7bc2c66d8ae1fc93bf87440', 'sha256': '0997f410c57a1f4e53b09e4be8f4a172d90edd9564368fb0847030937229b9f3'}, 'tokenizer_config.json': {'bytes': 1121, 'git_blob_sha1': '77053000a771610a7c97f7b1f06fdb03aa357128', 'sha256': None}, 'video_preprocessor_config.json': {'bytes': 385, 'git_blob_sha1': '3ba673a5ad7d4d13f54155ecd38b2a94a6dac8fe', 'sha256': None}, 'vocab.json': {'bytes': 6722759, 'git_blob_sha1': '0aa0ce0658d60ac4a5d609f4eadb0e8e43514176', 'sha256': None}}
MINIMUM_AVAILABLE_BYTES=85*1024**3
KERNELS={'linear_backend':'nvfp4_dynamic','nvfp4_dynamic_max_tokens':16,'unquantized_linear_backend':'flashinfer_cudnn','linear_backend_per_quant':{'fp8_w8a8':'cutlass'}}
COMPILATION={'pass_config':{'fuse_act_quant':True},'max_cudagraph_capture_size':64}

def run(args,timeout=10):
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=timeout)
        return {'exit_code':p.returncode,'stdout':p.stdout[:12000],'stderr':p.stderr[:1500]}
    except (OSError,subprocess.TimeoutExpired) as exc:return {'error':type(exc).__name__}

def snapshot(use_sudo=False):
    memory={}
    if Path('/proc/meminfo').exists():
        for line in Path('/proc/meminfo').read_text().splitlines():
            key,value=line.split(':',1)
            if key in {'MemTotal','MemAvailable','SwapTotal','SwapFree'}:memory[key]=int(value.split()[0])*1024
    prefix=['sudo','-n','docker'] if use_sudo else ['docker']
    return {'utc':datetime.now(timezone.utc).isoformat(),'os':platform.system(),'architecture':platform.machine(),
        'memory_bytes':memory,'disk_free_bytes':shutil.disk_usage(Path.home()).free,
        'gpu':run(['nvidia-smi','--query-gpu=name,driver_version,compute_cap','--format=csv,noheader']),
        'docker':run(prefix+['info','--format','{{.OSType}}/{{.Architecture}}']),'docker_prefix':prefix,
        'actions':'Read only; no account, service, process or GPU changes.'}

def blockers(state):
    problems=[]
    if state.get('os')!='Linux' or state.get('architecture') not in {'aarch64','arm64'}:problems.append('requires_linux_arm64')
    gpu=state.get('gpu',{})
    if gpu.get('exit_code')!=0 or 'GB10' not in gpu.get('stdout','') or not re.search(r'\b12\.1\b',gpu.get('stdout','')):problems.append('GB10_SM121_not_verified')
    if state.get('memory_bytes',{}).get('MemAvailable',0)<MINIMUM_AVAILABLE_BYTES:problems.append('insufficient_available_unified_memory')
    docker=state.get('docker',{})
    if docker.get('exit_code')!=0:problems.append('docker_access_unavailable')
    elif docker.get('stdout','').strip() not in {'linux/aarch64','linux/arm64'}:problems.append('docker_linux_arm64_not_verified')
    return problems

def validate_image_reference(image):
    if not re.fullmatch(r'nvcr\.io/nvidia/vllm@sha256:[a-f0-9]{64}',image):raise ValueError('Pin an NVIDIA vLLM image by a complete content digest')

def verify_checkpoint(weights:Path,revision:str):
    if revision!=REVISION:raise ValueError('Checkpoint revision has no reviewed upstream fingerprints')
    receipt=json.loads((weights/'914-gamelab-checkpoint-receipt.json').read_text())
    if receipt.get('repo')!=MODEL or receipt.get('revision')!=revision or receipt.get('status')!='checkpoint_bytes_verified_not_loaded':raise ValueError('Checkpoint receipt does not match the exact model/revision')
    seen=set();shards=[];total=0
    for row in receipt['files']:
        relative=Path(row['path'])
        if relative.is_absolute() or len(relative.parts)!=1 or '..' in relative.parts or row['path'] in seen:raise ValueError('Unsafe or duplicate checkpoint member')
        seen.add(row['path']);path=weights/relative
        official=EXPECTED_FILES.get(row['path'])
        if official is None or row['bytes']!=official['bytes']:raise ValueError('Checkpoint member differs from pinned upstream metadata')
        if path.is_symlink() or path.stat().st_size!=row['bytes']:raise ValueError('Checkpoint file changed')
        h=hashlib.sha256();git=hashlib.sha1();git.update(b'blob '+str(row['bytes']).encode()+b'\0')
        with path.open('rb') as source:
            for chunk in iter(lambda:source.read(4*1024*1024),b''):
                h.update(chunk)
                if not official['sha256']:git.update(chunk)
        if h.hexdigest()!=row['sha256'] or row.get('hub_lfs_sha256') and row['sha256']!=row['hub_lfs_sha256']:raise ValueError('Checkpoint checksum mismatch')
        if official['sha256'] and h.hexdigest()!=official['sha256'] or not official['sha256'] and git.hexdigest()!=official['git_blob_sha1']:raise ValueError('Checkpoint differs from the pinned upstream content hash')
        total+=row['bytes']
        if row['path'].endswith('.safetensors'):shards.append(row['path'])
    required={'config.json','model.safetensors.index.json','tokenizer.json','tokenizer_config.json','chat_template.jinja','preprocessor_config.json','processor_config.json','video_preprocessor_config.json','LICENSE'}
    if not required<=seen or seen!=set(EXPECTED_FILES) or len(shards)!=3 or total!=receipt['total_bytes']:raise ValueError('Incomplete checkpoint or multimodal processor assets')
    config=json.loads((weights/'config.json').read_text())
    if config.get('model_type')!='qwen3_5' or 'Qwen3_5ForConditionalGeneration' not in config.get('architectures',[]) or not config.get('vision_config'):raise ValueError('Expected conditional-generation architecture with vision encoder')
    index=json.loads((weights/'model.safetensors.index.json').read_text())
    if set(index['weight_map'].values())!=set(shards):raise ValueError('Shard index does not match downloaded weights')
    return {'revision':revision,'verified_files':len(seen),'verified_bytes':total,'vision_assets_present':True}

def serve_arguments():
    # Candidate differs from the full NVIDIA reference: 8K/two sequences and
    # no optional DFlash model. Actual startup/multimodal smoke tests remain.
    return ['serve','/models/qwen','--served-model-name',MODEL,'--host','0.0.0.0','--port','8000',
        '--kv-cache-dtype','fp8','--max-model-len','8192','--max-num-seqs','2','--async-scheduling',
        '--enable-flashinfer-autotune','--gpu-memory-utilization','0.60',
        '--kernel-config',json.dumps(KERNELS,separators=(',',':')),
        '--compilation-config',json.dumps(COMPILATION,separators=(',',':')),
        '--reasoning-parser','qwen3','--tool-call-parser','qwen3_xml','--enable-auto-tool-choice']

def docker_command(weights:Path,image=IMAGE,*,use_sudo=False):
    validate_image_reference(image);path=weights.resolve(strict=True)
    if not path.is_dir() or any(c in str(path) for c in [':',',','\n','\r']):raise ValueError('Invalid read-only weights mount')
    prefix=['sudo','-n','docker'] if use_sudo else ['docker']
    # Mount the public assets individually: Docker creates a traversable
    # container directory without changing the private host parent directory.
    # Keep NVIDIA's root-home prebuilt kernel caches in the pinned image.
    mounts=[]
    for name in EXPECTED_FILES:
        member=path/name
        if member.exists() and (member.is_symlink() or not member.stat().st_mode & 0o004):
            raise ValueError('Pinned public asset is not readable inside the restricted container: '+name)
        mounts.extend(['--mount','type=bind,src='+str(member)+',dst=/models/qwen/'+name+',readonly'])
    return prefix+['run','--rm','--init','--pull','never','--name','gamelab-qwen-vllm','--gpus','all',
        '--shm-size','16g','--memory','88g','--cpus','8','--cap-drop','ALL','--security-opt','no-new-privileges',
        '-p','127.0.0.1:8000:8000',*mounts,
        '--entrypoint','vllm',image]+serve_arguments()

def qualify(weights:Path,revision=REVISION,image=IMAGE,*,use_sudo=False):
    validate_image_reference(image)
    if revision!=REVISION:raise ValueError('Checkpoint revision has no reviewed upstream fingerprints')
    state=snapshot(use_sudo);problems=blockers(state);stage=None;local_image=None;verified=None
    receipt=weights/'914-gamelab-checkpoint-receipt.json'
    if receipt.is_file():
        value=json.loads(receipt.read_text());stage={k:value.get(k) for k in ['repo','revision','status','total_bytes','wall_seconds','peak_process_rss_bytes']}
        if stage['repo']!=MODEL or stage['revision']!=revision or stage['status']!='checkpoint_bytes_verified_not_loaded':problems.append('exact_checkpoint_not_verified')
    else:problems.append('exact_checkpoint_not_staged')
    if 'docker_access_unavailable' not in problems:
        local_image=run(state['docker_prefix']+['image','inspect',image,'--format','{{.Os}}/{{.Architecture}}'])
        if local_image.get('exit_code')!=0:problems.append('pinned_image_not_installed')
        elif local_image.get('stdout','').strip()!='linux/arm64':problems.append('local_image_not_linux_arm64')
    # Avoid hashing 20+ GiB when volatile admission checks already block launch.
    if not problems:
        try:verified=verify_checkpoint(weights,revision)
        except (OSError,ValueError,KeyError) as exc:problems.append('checkpoint_integrity_failed');state['checkpoint_error']=str(exc)[:300]
    return {'checked_utc':datetime.now(timezone.utc).isoformat(),'model':MODEL,'revision':revision,'image':image,
        'state':state,'blockers':problems,'checkpoint_stage':stage,'checkpoint_reverified':verified,'local_image':local_image,
        'status':'blocked' if problems else 'preflight_passed_not_started','minimum_available_bytes_policy':MINIMUM_AVAILABLE_BYTES,
        'memory_policy_note':'85 GiB is a conservative local admission policy for the 0.60-memory recipe, not a measured minimum or vendor guarantee.',
        'recipe_source':RECIPE,'candidate_modifications':'8K context, two sequences, no DFlash; not runtime-qualified.',
        'image_and_video_inference_tested':False,'inference_started':False,'training_performed':False}

def execute(weights:Path,revision=REVISION,image=IMAGE,*,use_sudo=False):
    receipt=qualify(weights,revision,image,use_sudo=use_sudo)
    if receipt['blockers']:raise RuntimeError('Readiness blocked: '+', '.join(receipt['blockers']))
    if blockers(snapshot(use_sudo)):raise RuntimeError('Machine state changed before launch')
    return subprocess.run(docker_command(weights,image,use_sudo=use_sudo),check=True)
