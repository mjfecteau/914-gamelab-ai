"""Operator failure-injection tests; every model/container interaction is mocked."""
import hashlib,json,os,subprocess,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import ExitStack
from gamelab.qwen_window import load_plan,data_url,smoke_tests,stop_owned_container,run_window
from gamelab import qwen_readiness as q
from test_capacity_window import FakeServices

class QwenWindowTests(unittest.TestCase):
    def test_modified_service_plan_and_other_model_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plan';raw=json.dumps({'services':['fixture.service'],'model':q.MODEL,'temporary_pause_approved':True}).encode();p.write_bytes(raw)
            self.assertEqual(load_plan(p,hashlib.sha256(raw).hexdigest())['services'],('fixture.service',))
            p.write_bytes(raw+b' ')
            with self.assertRaisesRegex(ValueError,'checksum'):load_plan(p,hashlib.sha256(raw).hexdigest())

    def test_container_cleanup_requires_the_same_window_label(self):
        with patch('gamelab.qwen_window.docker',return_value=json.dumps([{'Config':{'Labels':{}},'State':{'Running':True}}])) as calls:
            with self.assertRaisesRegex(RuntimeError,'outside'):stop_owned_container('synthetic-name','synthetic-window')
            self.assertEqual(calls.call_count,1)
        error=subprocess.CalledProcessError(1,['docker'],stderr='No such object: synthetic-name')
        with patch('gamelab.qwen_window.docker',side_effect=error):stop_owned_container('synthetic-name','synthetic-window')

    def test_smoke_tests_exercise_native_video_not_repeated_image_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);image=p/'a.png';image.write_bytes(b'synthetic');video=p/'b.mp4';video.write_bytes(b'synthetic');(p/'blue.png').write_bytes(b'synthetic');(p/'blue-red.mp4').write_bytes(b'synthetic')
            replies=[{'finish_reason':'stop','text':t} for t in ['914','RED','BLUE','RED THEN BLUE','BLUE THEN RED']]
            with patch('gamelab.qwen_window.chat',side_effect=replies) as calls:
                self.assertTrue(smoke_tests(image,video)['passed'])
            self.assertEqual(calls.call_args_list[3].args[0][1]['type'],'video_url')
            self.assertTrue(calls.call_args_list[3].args[0][1]['video_url']['url'].startswith('data:video/mp4;base64,'))

    def test_no_services_are_touched_without_approval_and_admin_authentication(self):
        with patch('gamelab.qwen_window.SystemdUser') as manager:
            with self.assertRaises(PermissionError):run_window(Path('.'),Path('.'),Path('.'),Path('.'),Path('unused'))
            with patch('gamelab.qwen_window.os.geteuid',return_value=1000):
                with self.assertRaises(PermissionError):run_window(Path('.'),Path('.'),Path('.'),Path('.'),Path('unused'),approved=True,owner=SimpleNamespace(pw_uid=1000))
            manager.assert_not_called()

    def test_incomplete_checkpoint_finishes_before_image_or_service_actions(self):
        incomplete={'repo':q.MODEL,'revision':q.REVISION,'status':'checkpoint_bytes_verified_not_loaded','files':[],'total_bytes':0}
        for receipt in [None,incomplete]:
            with self.subTest(receipt=receipt),tempfile.TemporaryDirectory() as d,ExitStack() as stack:
                p=Path(d);weights=p/'weights';weights.mkdir()
                if receipt is not None:(weights/'914-gamelab-checkpoint-receipt.json').write_text(json.dumps(receipt))
                for name,value in [('os.geteuid',0),('os.chown',None),('verify_bundle',None),('data_url','synthetic')]:
                    stack.enter_context(patch('gamelab.qwen_window.'+name,return_value=value))
                actions={name:stack.enter_context(patch('gamelab.qwen_window.'+name)) for name in ['docker','q.snapshot','capacity_window','time.sleep']}
                owner=SimpleNamespace(pw_uid=1000,pw_gid=1000,pw_name='synthetic-owner')
                result=run_window(weights,p/'bundle',p/'image',p/'video',p/'out',approved=True,owner=owner,services=['fixture.service'])
                self.assertEqual(result['phase'],'finished');self.assertEqual(result['status'],'incomplete')
                self.assertFalse(result['inference_started']);self.assertIsNotNone(result['error'])
                for action in actions.values():action.assert_not_called()
                self.assertFalse((p/'out/service-window.json').exists())

    def test_launcher_rejects_missing_or_incomplete_weights_before_sudo(self):
        incomplete={'repo':q.MODEL,'revision':q.REVISION,'status':'checkpoint_bytes_verified_not_loaded','files':[],'total_bytes':0}
        launcher=Path(__file__).resolve().parents[1]/'scripts/start_qwen_background.sh'
        for receipt in [None,incomplete]:
            with self.subTest(receipt=receipt),tempfile.TemporaryDirectory() as d:
                p=Path(d);weights=p/'weights';weights.mkdir();bin_dir=p/'bin';bin_dir.mkdir()
                if receipt is not None:(weights/'914-gamelab-checkpoint-receipt.json').write_text(json.dumps(receipt))
                # Platform/user probes are fixtures; sudo is a sentinel and never authenticates.
                for name,body in {'id':'printf "1000\\n"','uname':'printf "Linux\\n"','sudo':'touch "$GAMELAB_TEST_SUDO_MARKER"; exit 97'}.items():
                    executable=bin_dir/name;executable.write_text('#!/bin/sh\n'+body+'\n');executable.chmod(0o700)
                marker=p/'sudo-called';out=p/'out';env=dict(os.environ,PATH=str(bin_dir)+os.pathsep+os.environ.get('PATH',os.defpath),GAMELAB_TEST_SUDO_MARKER=str(marker))
                result=subprocess.run(['/bin/bash',str(launcher),'--output-root',str(out),'--','--weights='+str(weights)],capture_output=True,text=True,env=env,timeout=20)
                self.assertEqual(result.returncode,2,result.stderr)
                self.assertIn('Checkpoint is not ready',result.stderr)
                self.assertFalse(marker.exists());self.assertFalse(out.exists())

    def test_failed_preflight_after_pause_restores_the_original_running_states(self):
        with tempfile.TemporaryDirectory() as d,ExitStack() as stack:
            p=Path(d);weights=p/'weights';weights.mkdir();(weights/'914-gamelab-checkpoint-receipt.json').write_text('{}')
            image=p/'image';image.write_bytes(b'synthetic');video=p/'video';video.write_bytes(b'synthetic');(p/'blue.png').write_bytes(b'synthetic');(p/'blue-red.mp4').write_bytes(b'synthetic');manager=FakeServices();before=manager.rows.copy()
            for name,value in [('os.geteuid',0),('os.chown',None),('q.verify_checkpoint',{}),('verify_bundle',None),('SystemdUser',manager),('q.snapshot',{}),('q.blockers',[]),('socket.socket',__import__('unittest.mock',fromlist=['MagicMock']).MagicMock()),('q.qualify',{'blockers':['synthetic_admission_failure']})]:
                stack.enter_context(patch('gamelab.qwen_window.'+name,return_value=value))
            def fake_docker(args,**kwargs):
                if args[:2]==['image','inspect']:return json.dumps([{'Os':'linux','Architecture':'arm64'}])
                return 'synthetic timeout version'
            stack.enter_context(patch('gamelab.qwen_window.docker',side_effect=fake_docker))
            owner=SimpleNamespace(pw_uid=1000,pw_gid=1000,pw_name='synthetic-owner')
            result=run_window(weights,p/'bundle',image,video,p/'out',approved=True,owner=owner,services=list(manager.rows))
            self.assertEqual(result['status'],'incomplete');self.assertFalse(result['inference_started'])
            self.assertEqual(manager.rows['fixture-active.service']['ActiveState'],'active')
            self.assertEqual(json.loads((p/'out/service-window.json').read_text())['phase'],'restored')

    def test_final_admission_failure_records_actual_blocker_and_restores_services(self):
        ready={'os':'Linux','architecture':'aarch64','memory_bytes':{'MemAvailable':106*1024**3},'gpu':{'exit_code':0,'stdout':'NVIDIA GB10, 580.178.04, 12.1'},'docker':{'exit_code':0,'stdout':'linux/aarch64'}}
        for field,value,expected in [('memory_bytes',{'MemAvailable':q.MINIMUM_AVAILABLE_BYTES-1},'insufficient_available_unified_memory'),('gpu',{'error':'TimeoutExpired'},'GB10_SM121_not_verified')]:
            with self.subTest(blocker=expected),tempfile.TemporaryDirectory() as d,ExitStack() as stack:
                p=Path(d);weights=p/'weights';weights.mkdir();manager=FakeServices();before={name:dict(row) for name,row in manager.rows.items()}
                changed={**ready,field:value}
                for name,result in [('os.geteuid',0),('os.chown',None),('q.verify_checkpoint',{}),('verify_bundle',None),('data_url','synthetic'),('SystemdUser',manager),('q.qualify',{'blockers':[]})]:
                    stack.enter_context(patch('gamelab.qwen_window.'+name,return_value=result))
                stack.enter_context(patch('gamelab.qwen_window.q.snapshot',side_effect=[ready,changed]))
                stack.enter_context(patch('gamelab.qwen_window.socket.socket'))
                stack.enter_context(patch('gamelab.qwen_window.docker',return_value=json.dumps([{'Os':'linux','Architecture':'arm64'}])))
                command=stack.enter_context(patch('gamelab.qwen_window.q.docker_command'))
                launch=stack.enter_context(patch('gamelab.qwen_window.subprocess.run'))
                owner=SimpleNamespace(pw_uid=1000,pw_gid=1000,pw_name='synthetic-owner')
                result=run_window(weights,p/'bundle',p/'image',p/'video',p/'out',approved=True,owner=owner,services=list(manager.rows))
                saved=json.loads((p/'out/window-result.json').read_text())
                self.assertEqual(saved['launch_admission_state'],changed)
                self.assertEqual(saved['launch_admission_blockers'],[expected])
                self.assertIn(expected,result['error']['message']);self.assertFalse(result['inference_started'])
                self.assertEqual(result['status'],'incomplete');self.assertEqual(manager.rows,before)
                self.assertEqual(json.loads((p/'out/service-window.json').read_text())['phase'],'restored')
                command.assert_not_called();launch.assert_not_called()

class QwenWindowFailureInjectionTests(unittest.TestCase):
    def exercise(self,launch_error=None,cleanup_error=None):
        from unittest.mock import MagicMock
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);p=Path(self.temp.name);weights=p/'weights';weights.mkdir();(weights/'914-gamelab-checkpoint-receipt.json').write_text('{}')
        image=p/'red.png';image.write_bytes(b'fixture');video=p/'red-blue.mp4';video.write_bytes(b'fixture');(p/'blue.png').write_bytes(b'fixture');(p/'blue-red.mp4').write_bytes(b'fixture')
        manager=FakeServices();owner=SimpleNamespace(pw_uid=1000,pw_gid=1000,pw_name='fixture-owner')
        stack=ExitStack();self.addCleanup(stack.close)
        patches={'os.geteuid':0,'os.chown':None,'socket.socket':MagicMock(),'q.verify_checkpoint':{},'verify_bundle':None,'SystemdUser':manager,'q.qualify':{'blockers':[]},'q.snapshot':{},'q.blockers':[],
                 'q.docker_command':['docker','run','--name','fixture-name','--entrypoint','vllm',q.IMAGE,'serve','/models/qwen'],
                 'wait_for_model':None,'smoke_tests':{'passed':True},'evaluate':{'error':None,'status':'synthetic_test_only','metrics':{'cases':18}},'deterministic_baseline':{},'resource_sample':{'gpu_memory_bytes':None}}
        for key,value in patches.items():stack.enter_context(patch('gamelab.qwen_window.'+key,return_value=value))
        self.launch=stack.enter_context(patch('gamelab.qwen_window.subprocess.run',return_value=SimpleNamespace(stdout='a'*64)))
        if launch_error:self.launch.side_effect=launch_error
        self.cleanup=stack.enter_context(patch('gamelab.qwen_window.stop_owned_container',side_effect=cleanup_error))
        def fake_docker(args,**kwargs):return json.dumps([{'Os':'linux','Architecture':'arm64'}]) if args[:2]==['image','inspect'] else 'synthetic-only'
        stack.enter_context(patch('gamelab.qwen_window.docker',side_effect=fake_docker))
        result=run_window(weights,p/'bundle',image,video,p/'out',approved=True,owner=owner,services=list(manager.rows))
        return result,manager,p

    def test_successful_synthetic_window_stops_model_before_restoring_services(self):
        result,manager,p=self.exercise()
        self.assertEqual(result['status'],'completed');self.assertTrue(result['container_stopped'])
        self.assertEqual(manager.rows['fixture-active.service']['ActiveState'],'active');self.cleanup.assert_called_once()
        command=self.launch.call_args.args[0]
        self.assertEqual(command[command.index('--entrypoint')+1],'/usr/bin/timeout');self.assertIn('2700',command)
        self.assertEqual(json.loads((p/'out/service-window.json').read_text())['phase'],'restored')

    def test_lost_launch_response_still_cleans_up_the_named_window(self):
        result,manager,p=self.exercise(launch_error=subprocess.TimeoutExpired(['docker'],60))
        self.assertEqual(result['status'],'incomplete');self.assertTrue(result['container_stopped']);self.cleanup.assert_called_once()
        self.assertEqual(manager.rows['fixture-active.service']['ActiveState'],'active')

    def test_cleanup_failure_cannot_restart_competing_models(self):
        result,manager,p=self.exercise(cleanup_error=RuntimeError('synthetic daemon failure'))
        self.assertEqual(result['status'],'incomplete');self.assertFalse(result['container_stopped'])
        self.assertEqual(manager.rows['fixture-active.service']['ActiveState'],'inactive')
        self.assertEqual(json.loads((p/'out/service-window.json').read_text())['phase'],'restore_deferred_model_cleanup_unverified')

class ResourceAttributionTests(unittest.TestCase):
    def test_only_reported_processes_in_this_container_are_attributed(self):
        from gamelab.qwen_window import resource_sample
        owned='a'*64
        def fake_path(*parts):
            name='/'.join(str(x).strip('/') for x in parts)
            if name=='proc/meminfo':value='MemAvailable: 1024 kB\nSwapFree: 512 kB\n'
            elif name=='proc/111/cgroup':value='0::/docker/'+owned
            else:value='0::/other-workload'
            return SimpleNamespace(read_text=lambda:value)
        with patch('gamelab.qwen_window.Path',side_effect=fake_path),patch('gamelab.qwen_window.q.run',return_value={'exit_code':0,'stdout':'111, 2048\n222, 8192\n'}),patch('gamelab.qwen_window.docker',return_value='{}'):
            sample=resource_sample(owned,'synthetic-container','fixture')
        self.assertEqual(sample['gpu_memory_bytes'],2048*1024**2)
        self.assertEqual([r['pid'] for r in sample['gpu_processes']],[111])
