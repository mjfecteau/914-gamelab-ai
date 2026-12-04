"""Read-only machine preflight. Safe to run before installation or scheduling."""
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
from datetime import datetime,timezone
from pathlib import Path


def command(args):
    try:
        r=subprocess.run(args,capture_output=True,text=True,timeout=10)
        return {"exit_code":r.returncode,"stdout":r.stdout[:12000],"stderr":r.stderr[:1000]}
    except (OSError,subprocess.TimeoutExpired) as e:return {"error":type(e).__name__}


def probe():
    mem={}
    if Path('/proc/meminfo').exists():
        for line in Path('/proc/meminfo').read_text().splitlines():
            if line.split(':')[0] in {'MemTotal','MemAvailable','SwapTotal','SwapFree'}:
                k,v=line.split(':');mem[k]=int(v.strip().split()[0])*1024
    disk=shutil.disk_usage(Path.home());packages={}
    for name in ['playwright','torch','numpy','Pillow','fastapi','psycopg','opencv-python-headless','gymnasium','stable-baselines3','vllm']:
        try:packages[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:packages[name]=None
    docker=command(['docker','info','--format','{{.Architecture}}'])
    gpu=command(['nvidia-smi','--query-gpu=name,driver_version,compute_cap,memory.total,memory.used,utilization.gpu,power.draw','--format=csv,noheader'])
    allocations=command(['nvidia-smi','--query-compute-apps=used_gpu_memory','--format=csv,noheader,nounits'])
    blocks=[]
    if platform.machine()!='aarch64':blocks.append('not_msi_linux_aarch64')
    if docker.get('exit_code')!=0:blocks.append('container_engine_access_unavailable')
    if mem.get('MemAvailable',0)<85*1024**3:blocks.append('less_than_85_GiB_available_for_isolated_vllm_recipe')
    return {'checked_at':datetime.now(timezone.utc).isoformat(),'host':platform.node(),'os':platform.system(),'arch':platform.machine(),
            'memory_bytes':mem,'disk':{'total':disk.total,'used':disk.used,'free':disk.free},'packages':packages,
            'gpu':gpu,'gpu_process_allocations_mib':allocations,'docker':docker,'vllm_start_blockers':blocks,
            'actions':'read_only_no_jobs_stopped_no_weights_loaded'}


if __name__=='__main__':print(json.dumps(probe(),indent=2))
