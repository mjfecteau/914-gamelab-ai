"""Exercise staging permissions with tiny synthetic assets, never model weights."""
import hashlib,io,json,os,runpy,stat,sys,tempfile,unittest
from contextlib import ExitStack,redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from gamelab import qwen_readiness as q


class StagingPermissionTests(unittest.TestCase):
    def stage(self,root,*,existing=None,corrupt_download=False):
        weights=root/'weights';weights.mkdir(mode=0o700)
        unrelated=weights/'private-notes.txt';unrelated.write_bytes(b'private');unrelated.chmod(0o600)
        payloads={name:('synthetic '+name).encode() for name in ['LICENSE','model-00001-of-00003.safetensors','model-00002-of-00003.safetensors','model-00003-of-00003.safetensors']}
        entries=[{'rfilename':name,'size':len(data),'blobId':hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest(),'lfs':{'sha256':hashlib.sha256(data).hexdigest()}} for name,data in payloads.items()]
        pinned={entry['rfilename']:{'bytes':entry['size'],'git_blob_sha1':entry['blobId'],'sha256':entry['lfs']['sha256']} for entry in entries}
        if existing is not None:
            data=payloads['LICENSE'] if existing=='valid' else b'x'*len(payloads['LICENSE'])
            (weights/'LICENSE').write_bytes(data);(weights/'LICENSE').chmod(0o600)
        original_read_text=Path.read_text;original_open=Path.open;opened=[]
        def open_file(path,*args,**kwargs):
            stream=original_open(path,*args,**kwargs);opened.append(stream);return stream
        def read_text(path,*args,**kwargs):
            special={'/proc/self/cgroup':'0::/synthetic-stager','/sys/fs/cgroup/synthetic-stager/memory.max':'134217728','/sys/fs/cgroup/synthetic-stager/memory.swap.max':'0','/proc/meminfo':'MemAvailable: 1048576 kB\n'}
            return special[str(path)] if str(path) in special else original_read_text(path,*args,**kwargs)
        def urlopen(request,**kwargs):
            if isinstance(request,str):return io.BytesIO(json.dumps({'sha':q.REVISION,'private':False,'gated':False,'siblings':entries}).encode())
            name=request.full_url.rsplit('/',1)[1].split('?',1)[0];data=payloads[name]
            return io.BytesIO(b'x'*len(data) if corrupt_download else data)
        script=Path(__file__).resolve().parents[1]/'scripts/stage_primary_qwen.py'
        old_umask=os.umask(0o077)
        try:
            with ExitStack() as stack:
                stack.enter_context(patch.object(sys,'argv',[str(script),'--weights',str(weights),'--output',str(root/'out')]))
                stack.enter_context(patch.object(Path,'open',open_file))
                stack.enter_context(patch.object(Path,'read_text',read_text))
                stack.enter_context(patch.object(q,'EXPECTED_FILES',pinned))
                stack.enter_context(patch('urllib.request.urlopen',side_effect=urlopen))
                stack.enter_context(patch('shutil.disk_usage',return_value=SimpleNamespace(free=100*1024**3)))
                stack.enter_context(redirect_stdout(io.StringIO()))
                runpy.run_path(str(script),run_name='__main__')
        finally:
            for stream in opened:stream.close()
            os.umask(old_umask)
        return weights,payloads

    def test_only_verified_existing_and_downloaded_assets_are_readable(self):
        with tempfile.TemporaryDirectory() as d:
            weights,payloads=self.stage(Path(d),existing='valid')
            for name,data in payloads.items():
                self.assertEqual((weights/name).read_bytes(),data)
                self.assertEqual(stat.S_IMODE((weights/name).stat().st_mode),0o644)
            self.assertEqual(stat.S_IMODE(weights.stat().st_mode),0o700)
            for name in ['private-notes.txt','.stage.lock','914-gamelab-checkpoint-receipt.json']:
                self.assertEqual(stat.S_IMODE((weights/name).stat().st_mode),0o600)

    def test_corrupt_existing_asset_keeps_private_mode(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaisesRegex(AssertionError,'Existing file'):self.stage(root,existing='corrupt')
            self.assertEqual(stat.S_IMODE((root/'weights/LICENSE').stat().st_mode),0o600)
            self.assertFalse((root/'weights/914-gamelab-checkpoint-receipt.json').exists())

    def test_corrupt_download_stays_private_and_is_not_published(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaisesRegex(AssertionError,'mismatched'):self.stage(root,corrupt_download=True)
            self.assertEqual(stat.S_IMODE((root/'weights/LICENSE.part').stat().st_mode),0o600)
            self.assertFalse((root/'weights/LICENSE').exists())
            self.assertFalse((root/'weights/914-gamelab-checkpoint-receipt.json').exists())
