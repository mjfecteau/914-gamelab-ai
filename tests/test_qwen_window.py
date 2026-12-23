"""Operator failure-injection tests; every model/container interaction is mocked."""
import contextlib,hashlib,io,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import ExitStack
from urllib.error import HTTPError
from gamelab.qwen_window import ChatResponseError,ERROR_BODY_BYTES,chat,load_plan,data_url,main,smoke_tests,stop_owned_container,run_window
from gamelab.capacity_window import journal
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

    def test_partial_smoke_results_survive_transport_failure_without_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);image=p/'red.png';image.write_bytes(b'synthetic');video=p/'red-blue.mp4';video.write_bytes(b'synthetic')
            report_path=p/'smoke-tests.json'
            failure=ChatResponseError(400,'Unsupported image request')
            with patch('gamelab.qwen_window.chat',side_effect=[{'finish_reason':'stop','text':'914'},failure]) as calls:
                with self.assertRaises(ChatResponseError):
                    smoke_tests(image,video,progress=lambda report:journal(report_path,report))
            saved=json.loads(report_path.read_text())
            self.assertEqual(len(saved['checks']),1);self.assertEqual(saved['checks'][0]['kind'],'text');self.assertTrue(saved['checks'][0]['pass'])
            self.assertFalse(saved['completed']);self.assertFalse(saved['passed'])
            self.assertEqual(saved['failure']['kind'],'image');self.assertEqual(saved['failure']['fixture'],'red.png')
            self.assertEqual(saved['failure']['http_status'],400);self.assertIn('Unsupported image request',saved['failure']['message'])
            self.assertEqual(calls.call_count,2)

    def test_explicit_partial_smoke_mode_attempts_five_controls_once(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);image=p/'red.png';video=p/'red-blue.mp4'
            for path in [image,image.with_name('blue.png'),video,video.with_name('blue-red.mp4')]:path.write_bytes(b'synthetic')
            replies=[{'finish_reason':'stop','text':text} for text in ['914','RED','BLUE']]+[ChatResponseError(400,'Unsupported video order one'),ChatResponseError(400,'Unsupported video order two')]
            saved=[]
            with patch('gamelab.qwen_window.chat',side_effect=replies) as calls:
                report=smoke_tests(image,video,continue_on_error=True,progress=saved.append)
            self.assertEqual(calls.call_count,5);self.assertEqual(len(report['checks']),5)
            self.assertTrue(report['completed']);self.assertFalse(report['passed'])
            self.assertEqual([row['pass'] for row in report['checks']],[True,True,True,False,False])
            self.assertEqual([row['fixture'] for row in report['failures']],['red-blue.mp4','blue-red.mp4'])
            self.assertEqual([row['http_status'] for row in report['failures']],[400,400])
            self.assertEqual(saved[0]['checks'],[]);self.assertEqual(saved[0]['failures'],[])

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
    def exercise(self,launch_error=None,cleanup_error=None,smoke_error=None,resource_bytes=None,smoke_report=None,benchmark_partial=False,hold_seconds=0):
        from unittest.mock import MagicMock
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);p=Path(self.temp.name);weights=p/'weights';weights.mkdir();(weights/'914-gamelab-checkpoint-receipt.json').write_text('{}')
        image=p/'red.png';image.write_bytes(b'fixture');video=p/'red-blue.mp4';video.write_bytes(b'fixture');(p/'blue.png').write_bytes(b'fixture');(p/'blue-red.mp4').write_bytes(b'fixture')
        manager=FakeServices();owner=SimpleNamespace(pw_uid=1000,pw_gid=1000,pw_name='fixture-owner')
        stack=ExitStack();self.addCleanup(stack.close)
        patches={'os.geteuid':0,'os.chown':None,'socket.socket':MagicMock(),'q.verify_checkpoint':{},'verify_bundle':None,'SystemdUser':manager,'q.qualify':{'blockers':[]},'q.snapshot':{},'q.blockers':[],
                 'q.docker_command':['docker','run','--name','fixture-name','--entrypoint','vllm',q.IMAGE,'serve','/models/qwen'],
                 'wait_for_model':None,'smoke_tests':smoke_report if smoke_report is not None else {'passed':True},'evaluate':{'error':None,'status':'synthetic_test_only','metrics':{'cases':18}},'deterministic_baseline':{},'resource_sample':{'gpu_memory_bytes':resource_bytes},'time.sleep':None}
        self.stage_mocks={key:stack.enter_context(patch('gamelab.qwen_window.'+key,return_value=value)) for key,value in patches.items()}
        if smoke_error:stack.enter_context(patch('gamelab.qwen_window.smoke_tests',side_effect=smoke_error))
        self.launch=stack.enter_context(patch('gamelab.qwen_window.subprocess.run',return_value=SimpleNamespace(stdout='a'*64)))
        if launch_error:self.launch.side_effect=launch_error
        self.cleanup=stack.enter_context(patch('gamelab.qwen_window.stop_owned_container',side_effect=cleanup_error))
        def fake_docker(args,**kwargs):return json.dumps([{'Os':'linux','Architecture':'arm64'}]) if args[:2]==['image','inspect'] else 'synthetic-only'
        stack.enter_context(patch('gamelab.qwen_window.docker',side_effect=fake_docker))
        result=run_window(weights,p/'bundle',image,video,p/'out',approved=True,owner=owner,services=list(manager.rows),benchmark_text_with_partial_modalities=benchmark_partial,post_baseline_hold_seconds=hold_seconds)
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

    def test_smoke_failure_keeps_phase_and_ready_gpu_sample_after_cleanup(self):
        sample=73783050240
        result,manager,p=self.exercise(smoke_error=ChatResponseError(400,'Unsupported media request'),resource_bytes=sample)
        self.assertEqual(result['phase'],'finished');self.assertEqual(result['status'],'incomplete')
        self.assertEqual(result['failure_phase'],'smoke_tests');self.assertEqual(result['error']['phase'],'smoke_tests')
        self.assertEqual(result['gpu_memory_bytes'],sample);self.assertIn('recorded',result['gpu_memory_scope'])
        self.assertTrue(result['container_stopped']);self.cleanup.assert_called_once()
        self.assertNotIn('metrics',result);self.assertEqual(manager.rows['fixture-active.service']['ActiveState'],'active')
        self.assertEqual(json.loads((p/'out/service-window.json').read_text())['phase'],'restored')

    def test_partial_modalities_require_flag_and_passed_text_before_baseline(self):
        for enabled,text_pass in [(False,True),(True,False)]:
            with self.subTest(enabled=enabled,text_pass=text_pass):
                smoke={'passed':False,'checks':[{'kind':'text','pass':text_pass},{'kind':'video','pass':False}]}
                result,manager,p=self.exercise(smoke_report=smoke,benchmark_partial=enabled,hold_seconds=300)
                self.assertEqual(result['status'],'incomplete');self.assertEqual(result['failure_phase'],'smoke_tests')
                self.assertFalse(result['multimodal_qualified']);self.assertNotIn('metrics',result)
                self.stage_mocks['evaluate'].assert_not_called();self.stage_mocks['time.sleep'].assert_not_called()
                self.assertTrue(result['container_stopped']);self.assertEqual(manager.rows['fixture-active.service']['ActiveState'],'active')

    def test_partial_baseline_completion_has_explicit_partial_status_and_bounded_hold(self):
        smoke={'passed':False,'checks':[{'kind':'text','pass':True},{'kind':'video','pass':False}]}
        result,manager,p=self.exercise(smoke_report=smoke,benchmark_partial=True,hold_seconds=300)
        self.assertEqual(result['status'],'completed_with_modality_failures')
        self.assertEqual(result['metrics']['cases'],18);self.assertTrue(result['text_control_passed']);self.assertFalse(result['multimodal_qualified'])
        self.assertTrue(result['post_baseline_hold_completed']);self.assertTrue(result['post_baseline_diagnostics_excluded_from_benchmark_metrics'])
        self.stage_mocks['time.sleep'].assert_called_once_with(300)
        self.stage_mocks['evaluate'].assert_called_once()
        self.assertEqual(self.stage_mocks['evaluate'].call_args.kwargs['request_profile'],'vllm_qwen_nonthinking_v1')
        self.assertTrue(result['container_stopped']);self.assertEqual(manager.rows['fixture-active.service']['ActiveState'],'active')


class WindowArgumentTests(unittest.TestCase):
    def arguments(self,*extra):
        return ['operator','--weights','unused','--bundle','unused','--image-fixture','unused','--video-fixture','unused','--output','unused','--service-plan','unused','--expected-plan-sha256','0'*64,*extra]

    def test_hold_outside_bounds_is_rejected_before_window_or_plan_actions(self):
        for seconds in [-1,301]:
            with self.subTest(seconds=seconds),patch('gamelab.qwen_window.SystemdUser') as manager:
                with self.assertRaises(ValueError):run_window(Path('.'),Path('.'),Path('.'),Path('.'),Path('unused'),post_baseline_hold_seconds=seconds)
                manager.assert_not_called()
            with patch.object(sys,'argv',self.arguments('--post-baseline-hold-seconds',str(seconds))),patch('gamelab.qwen_window.load_plan') as load,contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:main()
                self.assertEqual(caught.exception.code,2);load.assert_not_called()

    def test_partial_cli_result_exits_nonzero_and_forwards_explicit_options(self):
        args=self.arguments('--execute','--confirm-service-pause','--benchmark-text-with-partial-modalities','--post-baseline-hold-seconds','300')
        owner=SimpleNamespace(pw_uid=1000)
        with patch.object(sys,'argv',args),patch.dict(os.environ,{'SUDO_USER':'synthetic-owner'}),patch('gamelab.qwen_window.pwd.getpwnam',return_value=owner),patch('gamelab.qwen_window.signal.signal'),patch('gamelab.qwen_window.load_plan',return_value={'services':['synthetic.service'],'owner_uid':1000}),patch('gamelab.qwen_window.run_window',return_value={'status':'completed_with_modality_failures','error':None}) as run,contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:main()
        self.assertEqual(caught.exception.code,2)
        self.assertTrue(run.call_args.kwargs['benchmark_text_with_partial_modalities'])
        self.assertEqual(run.call_args.kwargs['post_baseline_hold_seconds'],300)


class ChatTransportTests(unittest.TestCase):
    def test_http400_preserves_server_message_without_request_text_or_media(self):
        prompt='PRIVATE_SYNTHETIC_PROMPT';media='data:image/png;base64,PRIVATE_SYNTHETIC_MEDIA'
        content=[{'type':'text','text':prompt},{'type':'image_url','image_url':{'url':media}}]
        body=json.dumps({'error':{'message':'Unsupported media for '+prompt+': '+media,'input':content}}).encode()
        error=HTTPError('http://127.0.0.1:8000/v1/chat/completions',400,'Bad Request',{},io.BytesIO(body))
        with patch('gamelab.qwen_window.urlopen',side_effect=error) as calls:
            with self.assertRaises(ChatResponseError) as caught:chat(content)
        value=caught.exception
        self.assertEqual(value.http_status,400);self.assertIn('Unsupported media',str(value))
        self.assertNotIn(prompt,str(value));self.assertNotIn('PRIVATE_SYNTHETIC_MEDIA',str(value));self.assertNotIn('input',str(value))
        self.assertIn('[request text omitted]',value.detail);self.assertIn('[media omitted]',value.detail)
        self.assertEqual(calls.call_count,1)

    def test_http_error_body_read_and_saved_detail_are_bounded(self):
        reads=[]
        class ErrorBody(io.BytesIO):
            def read(self,size=-1):reads.append(size);return super().read(size)
        body=ErrorBody(b'Server rejected media: '+b'x'*(ERROR_BODY_BYTES*20))
        error=HTTPError('http://127.0.0.1:8000/v1/chat/completions',400,'Bad Request',{},body)
        with patch('gamelab.qwen_window.urlopen',side_effect=error) as calls:
            with self.assertRaises(ChatResponseError) as caught:chat('synthetic request')
        self.assertEqual(reads,[ERROR_BODY_BYTES+1]);self.assertEqual(calls.call_count,1)
        self.assertTrue(caught.exception.body_truncated);self.assertLessEqual(len(caught.exception.detail),ERROR_BODY_BYTES)
        self.assertIn('Server rejected media',caught.exception.detail);self.assertTrue(caught.exception.detail.endswith('[truncated]'))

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
