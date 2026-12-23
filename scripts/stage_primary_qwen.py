"""Stage only the pinned public NVIDIA inference checkpoint; never load it."""
import argparse,datetime,fcntl,hashlib,json,os,resource,shutil,sys,time,urllib.request,urllib.parse
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.qwen_readiness import MODEL as REPO,REVISION,EXPECTED_FILES
parser=argparse.ArgumentParser(description='Stage only the pinned public inference checkpoint inside a verified 128 MiB/no-swap cgroup')
parser.add_argument('--weights',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args();ROOT=args.output;DEST=args.weights
ROOT.mkdir(mode=0o700,exist_ok=True);DEST.mkdir(parents=True,mode=0o700,exist_ok=True)
cgroup=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split(':',2)[2].lstrip('/')
assert (cgroup/'memory.max').read_text().strip()=='134217728', 'Must run inside the verified 128 MiB cgroup'
assert (cgroup/'memory.swap.max').read_text().strip()=='0', 'Must not add swap load'
def headroom():
 available=next(int(line.split()[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
 if available<384*1024**2:raise TimeoutError('Available host memory fell below 384 MiB; partials preserved')
headroom()
(ROOT/'session-started.json').open('x').write(json.dumps({'repo':REPO,'revision':REVISION})+'\n')
lock=(DEST/'.stage.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
started=time.monotonic();rows=[]
def write(name,value):
 p=ROOT/name;t=p.with_name(p.name+'.tmp');t.write_text(json.dumps(value,indent=2)+'\n');os.replace(t,p)
def digest(path,algorithm='sha256',git=False):
 h=hashlib.new(algorithm)
 if git:h.update(b'blob '+str(path.stat().st_size).encode()+b'\0')
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(4*1024*1024),b''):h.update(chunk)
 return h.hexdigest()
with urllib.request.urlopen('https://huggingface.co/api/models/'+REPO+'/revision/'+REVISION+'?blobs=true',timeout=20) as response:
 metadata=json.loads(response.read(4000000))
assert metadata['sha']==REVISION and not metadata.get('private') and not metadata.get('gated')
write('pinned-hub-metadata.json',metadata)
files=[f for f in metadata['siblings'] if f['rfilename'] not in ['.gitattributes','README.md','.quant_summary.txt']]
assert {f['rfilename'] for f in files}==set(EXPECTED_FILES)
for entry in files:
 pinned=EXPECTED_FILES[entry['rfilename']]
 assert entry['size']==pinned['bytes'] and entry['blobId']==pinned['git_blob_sha1']
 if pinned['sha256']:assert (entry.get('lfs') or {}).get('sha256')==pinned['sha256']
assert len([f for f in files if f['rfilename'].endswith('.safetensors')])==3
assert all('/' not in f['rfilename'] and '..' not in f['rfilename'] and (f['rfilename']=='LICENSE' or f['rfilename'].endswith(('.json','.safetensors','.jinja','.txt'))) for f in files)
expected=sum(f['size'] for f in files)
assert shutil.disk_usage(DEST).free>expected+5*1024**3
def verify(path,entry):
 if not path.is_file() or path.is_symlink() or path.stat().st_size!=entry['size']:return False
 lfs=entry.get('lfs') or {}
 return digest(path)==lfs['sha256'] if lfs.get('sha256') else digest(path,'sha1',True)==entry['blobId']
def progress(name,downloaded):
 write('download-progress.json',{'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'pid':os.getpid(),'revision':REVISION,'file':name,'file_downloaded_bytes':downloaded,'verified_files':len(rows),'expected_total_bytes':expected,'wall_seconds':time.monotonic()-started,'inference_started':False})
try:
 for entry in sorted(files,key=lambda e:(e['rfilename'].endswith('.safetensors'),e['rfilename'])):
  name=entry['rfilename'];target=DEST/name;part=DEST/(name+'.part')
  if target.exists():
   assert verify(target,entry),'Existing file does not match the pinned checkpoint; preserve it for review'
  else:
   for attempt in range(3):
    assert not part.is_symlink(), 'Refuse a symlink partial'
    offset=part.stat().st_size if part.exists() else 0
    if offset==entry['size']:break
    assert offset<entry['size']
    url='https://huggingface.co/'+REPO+'/resolve/'+REVISION+'/'+urllib.parse.quote(name)+'?download=true'
    headers={'User-Agent':'914-GameLab-checkpoint-stager/1'}
    if offset:headers['Range']='bytes='+str(offset)+'-'
    try:
     with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=60) as source:
      if offset and (source.status!=206 or not source.headers.get('Content-Range','').startswith('bytes '+str(offset)+'-')):raise ValueError('Range resume unavailable or mismatched; partial file retained')
      with part.open('ab' if offset else 'wb') as sink:
       written=offset;last=time.monotonic()
       while True:
        if time.monotonic()-started>3600:raise TimeoutError('One-hour staging budget exceeded; partial files retained')
        headroom()
        chunk=source.read(1024*1024)
        if not chunk:break
        sink.write(chunk);written+=len(chunk)
        if written>entry['size']:raise ValueError('Unexpected file length')
        if time.monotonic()-last>3:progress(name,written);last=time.monotonic()
     if part.stat().st_size==entry['size']:break
    except (OSError,TimeoutError) as exc:
     progress(name,part.stat().st_size if part.exists() else 0)
     if attempt==2:raise
   assert verify(part,entry),'Incomplete or mismatched file; no ready claim'
   os.replace(part,target)
  # Only verified public assets are mounted individually into the restricted
  # container. Keep the parent private and leave unverified partials untouched.
  target.chmod(0o644)
  rows.append({'path':name,'bytes':target.stat().st_size,'sha256':digest(target),'hub_lfs_sha256':(entry.get('lfs') or {}).get('sha256'),'git_blob_sha1':entry.get('blobId')})
  progress(name,target.stat().st_size)
  print(json.dumps({'verified':name,'bytes':target.stat().st_size,'files_complete':len(rows)}),flush=True)
 receipt={'status':'checkpoint_bytes_verified_not_loaded','repo':REPO,'revision':REVISION,'destination':str(DEST),'files':rows,'total_bytes':sum(r['bytes'] for r in rows),'wall_seconds':time.monotonic()-started,'peak_process_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,'inference_started':False,'training_performed':False,'existing_workloads_changed':False}
 write('checkpoint-receipt.json',receipt);(DEST/'914-gamelab-checkpoint-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:v for k,v in receipt.items() if k!='files'}),flush=True)
except Exception as exc:
 write('staging-failure.json',{'status':'incomplete_not_ready','error_type':type(exc).__name__,'error':str(exc)[:300],'verified_files':rows,'wall_seconds':time.monotonic()-started,'inference_started':False,'partial_files_preserved':True})
 raise
