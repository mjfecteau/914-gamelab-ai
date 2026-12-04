"""Conservative candidate derived from NVIDIA's exact Spark NVFP4 recipe.

Does not install, download, stop jobs or start anything without --execute.
Preflight must pass; first startup still needs image/model revision verification.
"""
import argparse
import json
import os
import subprocess
from pathlib import Path

from probe_worker import probe

SOURCE='https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/models/qwen/qwen3.8-27b/dgx-spark/linux/vllm/128gb/nvfp4/recipe.yaml'


def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true')
    p.add_argument('--image',default='nvcr.io/nvidia/vllm:26.10.pre1-py3')
    p.add_argument('--weights',type=Path,default=Path('/home/mfecteau/Models/GameLab/Qwen3.8-27B-NVFP4'))
    p.add_argument('--revision',help='Exact reviewed checkpoint commit SHA')
    args=p.parse_args();receipt=probe()
    if not args.weights.is_dir():receipt['vllm_start_blockers'].append('requested_nvfp4_weights_not_staged')
    if not args.revision or len(args.revision)!=40:receipt['vllm_start_blockers'].append('checkpoint_revision_not_pinned')
    if '@sha256:' not in args.image:receipt['vllm_start_blockers'].append('arm64_image_digest_not_pinned')
    config=['vllm','serve','/models/qwen','--served-model-name','nvidia/Qwen3.8-27B-NVFP4',
        '--host','0.0.0.0','--port','8000','--kv-cache-dtype','fp8','--max-model-len','8192','--max-num-seqs','2',
        '--async-scheduling','--enable-flashinfer-autotune','--gpu-memory-utilization','0.60',
        '--kernel-config','{"linear_backend":"nvfp4_dynamic","nvfp4_dynamic_max_tokens":16,"unquantized_linear_backend":"flashinfer_cudnn","linear_backend_per_quant":{"fp8_w8a8":"cutlass"}}',
        '--compilation-config','{"pass_config":{"fuse_act_quant":true},"max_cudagraph_capture_size":64}',
        '--reasoning-parser','qwen3','--tool-call-parser','qwen3_xml','--enable-auto-tool-choice']
    receipt.update(recipe_source=SOURCE,status='blocked' if receipt['vllm_start_blockers'] else 'preflight_passed_not_started',
        candidate_vllm_command=config,modifications='8K context, two sequences, no DFlash dependency; must smoke-test before qualification',
        multimodal='Image encoder retained; timestamped frame sampling for videos')
    print(json.dumps(receipt,indent=2))
    if not args.execute:return
    if receipt['vllm_start_blockers']:raise SystemExit('Preflight blocked; existing workloads remain untouched')
    # Loopback publication; never host networking or an internet-facing bind.
    command=['docker','run','--rm','--init','--name','gamelab-vllm','--gpus','all','--shm-size','16g',
        '--memory','88g','--cpus','8','--cap-drop','ALL','--security-opt','no-new-privileges',
        '-p','127.0.0.1:8000:8000','-v',str(args.weights.resolve())+':/models/qwen:ro',
        '--entrypoint','vllm',args.image,*config[1:]]
    subprocess.run(command,check=True)


if __name__=='__main__':main()
