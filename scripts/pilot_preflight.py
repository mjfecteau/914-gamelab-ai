"""Read-only MSI qualification; no installs, downloads, model loads or job termination."""
import argparse
import datetime
import json
import platform
import subprocess
from pathlib import Path
from urllib.request import urlopen

p = argparse.ArgumentParser()
p.add_argument('--output', type=Path, required=True)
p.add_argument('--training-python', default='python3')
p.add_argument('--minimum-free-gib', type=float, default=85)
a = p.parse_args()
if a.output.exists(): raise SystemExit('Use a new receipt path')
memory = {}
for line in Path('/proc/meminfo').read_text().splitlines():
    key, value = line.split(':', 1)
    if key in {'MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'}: memory[key] = int(value.split()[0]) * 1024
def command(args, timeout=10):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return {'exit_code': r.returncode, 'stdout': r.stdout[:2500], 'stderr': r.stderr[:1000]}
    except Exception as exc: return {'error': type(exc).__name__}
r = {'checked_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
     'architecture': platform.machine(), 'memory_bytes': memory,
     'minimum_available_gib_policy': a.minimum_free_gib,
     'gpu': command(['nvidia-smi', '--query-gpu=name,driver_version,compute_cap', '--format=csv,noheader']),
     'gpu_process_allocations': command(['nvidia-smi', '--query-compute-apps=pid,process_name,used_memory', '--format=csv,noheader']),
     'disk': command(['df', '-B1', str(Path.home())]),
     'docker': command(['docker', 'info', '--format', '{{.OSType}}/{{.Architecture}}']),
     'actions': 'read_only_no_jobs_stopped_no_model_weights_loaded', 'blockers': []}
if r['architecture'] not in ('aarch64', 'arm64'): r['blockers'].append('ARM64_not_verified')
if memory.get('MemAvailable', 0) < a.minimum_free_gib * 2**30: r['blockers'].append('insufficient_unified_memory_headroom')
if r['docker'].get('exit_code') != 0: r['blockers'].append('NVIDIA_vLLM_container_access_unavailable')
try:
    r['served_models'] = json.loads(urlopen('http://127.0.0.1:8000/v1/models', timeout=4).read(1_000_000))
except Exception as exc:
    r['served_models'] = {'error': type(exc).__name__}; r['blockers'].append('primary_vLLM_endpoint_not_serving')
code = '''import importlib.metadata as m,json
v={}
for n in ['torch','transformers','peft','datasets','accelerate','bitsandbytes']:
 try:v[n]=m.version(n)
 except m.PackageNotFoundError:v[n]=None
print(json.dumps({'versions':v}))
from transformers.models.auto.configuration_auto import CONFIG_MAPPING
print(json.dumps({'qwen3_5_configuration_supported':'qwen3_5' in CONFIG_MAPPING}))
'''
r['existing_training_env'] = command([a.training_python, '-c', code], timeout=25)
if '"qwen3_5_configuration_supported": true' not in r['existing_training_env'].get('stdout', ''):
    r['blockers'].append('existing_training_transformers_stack_not_qualified_for_Qwen3_5_architecture')
r['trainable_checkpoint'] = 'not_qualified_no_unquantized_Qwen3.8_27B_base_selected'
r['blockers'].append('trainable_base_and_loader_qualification_required')
r['status'] = 'blocked' if r['blockers'] else 'preflight_checks_passed'
a.output.parent.mkdir(parents=True, exist_ok=True);a.output.write_text(json.dumps(r, indent=2))
print(json.dumps(r, indent=2))
