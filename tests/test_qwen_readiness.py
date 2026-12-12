import copy,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from gamelab.qwen_readiness import (MODEL,REVISION,IMAGE,EXPECTED_FILES,blockers,validate_image_reference,
    verify_checkpoint,docker_command,qualify,execute,serve_arguments)

def ready():
    return {'os':'Linux','architecture':'aarch64','memory_bytes':{'MemAvailable':100*1024**3},
        'gpu':{'exit_code':0,'stdout':'NVIDIA GB10, 580.178.04, 12.1\n'},
        'docker':{'exit_code':0,'stdout':'linux/aarch64\n'},'docker_prefix':['docker']}

class QwenReadinessTests(unittest.TestCase):
    def test_live_admission_requires_capacity_gpu_and_container_access(self):
        self.assertEqual(blockers(ready()),[])
        s=ready();s['memory_bytes']['MemAvailable']=11*1024**3;s['docker']={'exit_code':1}
        self.assertIn('insufficient_available_unified_memory',blockers(s));self.assertIn('docker_access_unavailable',blockers(s))
        s=ready();s['architecture']='x86_64';s['gpu']['stdout']='RTX 4060, 580.0, 8.9'
        self.assertIn('requires_linux_arm64',blockers(s));self.assertIn('GB10_SM121_not_verified',blockers(s))

    def test_image_and_revision_must_be_real_digest_shapes(self):
        validate_image_reference(IMAGE)
        for image in ['nvcr.io/nvidia/vllm:latest','nvcr.io/nvidia/vllm@sha256:x','evil.example/vllm@sha256:'+'a'*64]:
            with self.assertRaises(ValueError):validate_image_reference(image)
        with self.assertRaises(ValueError):qualify(Path('/unused'),'z'*40)
        with self.assertRaises(ValueError):qualify(Path('/unused'),'a'*40)

    def test_candidate_preserves_vision_readonly_weights_and_loopback_publication(self):
        with tempfile.TemporaryDirectory() as d:
            command=docker_command(Path(d))
        self.assertIn('127.0.0.1:8000:8000',command);self.assertIn('--pull',command);self.assertIn('never',command)
        mounts=[s for s in command if 'dst=/models/qwen/' in s]
        self.assertEqual(len(mounts),len(EXPECTED_FILES));self.assertTrue(all(s.endswith(',readonly') for s in mounts))
        self.assertFalse(any('src='+d+',dst=' in s for s in mounts));self.assertNotIn('HOME=/tmp',command)
        for unsafe in ['--privileged','--network','--language-model-only','--trust-remote-code']:
            self.assertNotIn(unsafe,command)
        self.assertEqual(serve_arguments()[serve_arguments().index('--gpu-memory-utilization')+1],'0.60')

    def test_blocked_preflight_does_not_hash_twenty_gib_or_launch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'914-gamelab-checkpoint-receipt.json').write_text(json.dumps({'repo':MODEL,'revision':REVISION,'status':'checkpoint_bytes_verified_not_loaded','total_bytes':22_000_000_000}))
            s=ready();s['memory_bytes']['MemAvailable']=11*1024**3;s['docker']={'exit_code':1}
            with patch('gamelab.qwen_readiness.snapshot',return_value=s),patch('gamelab.qwen_readiness.verify_checkpoint') as verify:
                r=qualify(root);self.assertFalse(verify.called);self.assertFalse(r['inference_started']);self.assertFalse(r['image_and_video_inference_tested'])
            with patch('gamelab.qwen_readiness.qualify',return_value=r),patch('gamelab.qwen_readiness.subprocess.run') as launch:
                with self.assertRaises(RuntimeError):execute(root)
                launch.assert_not_called()

    def test_state_change_immediately_before_launch_is_rejected(self):
        s=ready();s['memory_bytes']['MemAvailable']=5*1024**3
        with patch('gamelab.qwen_readiness.qualify',return_value={'blockers':[]}),patch('gamelab.qwen_readiness.snapshot',return_value=s),patch('gamelab.qwen_readiness.subprocess.run') as launch:
            with self.assertRaisesRegex(RuntimeError,'changed'):execute(Path('/unused'))
            launch.assert_not_called()

    def test_exact_checkpoint_identity_and_path_boundaries(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'914-gamelab-checkpoint-receipt.json'
            r={'repo':'some/other-model','revision':REVISION,'status':'checkpoint_bytes_verified_not_loaded','files':[]}
            p.write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError,'exact model'):verify_checkpoint(root,REVISION)
            r['repo']=MODEL;r['files']=[{'path':'../outside','bytes':1}];p.write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError,'Unsafe'):verify_checkpoint(root,REVISION)

    def test_self_attested_checksums_cannot_replace_pinned_upstream_content(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);raw=b'x'*EXPECTED_FILES['config.json']['bytes'];(root/'config.json').write_bytes(raw)
            r={'repo':MODEL,'revision':REVISION,'status':'checkpoint_bytes_verified_not_loaded',
               'files':[{'path':'config.json','bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}]}
            (root/'914-gamelab-checkpoint-receipt.json').write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError,'upstream content hash'):verify_checkpoint(root,REVISION)

if __name__=='__main__':unittest.main()
