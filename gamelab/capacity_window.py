"""Explicit, journalled temporary window for the owner's existing user services."""
from __future__ import annotations
import json,os,re,subprocess
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path

def service_names(names):
    if not names or len(names)>8 or len(set(names))!=len(names) or any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@:-]{0,180}\.service',n) for n in names):
        raise ValueError('Use a unique explicit list of at most eight user service names')
    return tuple(names)

class SystemdUser:
    def __init__(self,prefix=None):self.prefix=prefix or []
    def call(self,args,timeout=120):
        return subprocess.run([*self.prefix,'systemctl','--user',*args],check=True,capture_output=True,text=True,timeout=timeout).stdout
    def state(self,name):
        service_names([name])
        raw=self.call(['show',name,'-p','ActiveState','-p','SubState','-p','UnitFileState','-p','MainPID'])
        data=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
        if data.get('ActiveState') not in {'active','inactive'}:raise RuntimeError('Service has a transitional or failed state: '+name)
        return data
    def stop(self,names):
        if names:self.call(['stop',*names])
    def start(self,names):
        if names:self.call(['start',*names])

class ServiceRestoreError(RuntimeError):pass

def journal(path:Path,state):
    state['updated_utc']=datetime.now(timezone.utc).isoformat()
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(state,indent=2)+'\n')
    if os.geteuid()==0:
        parent=path.parent.stat();os.chown(temp,parent.st_uid,parent.st_gid)
    temp.replace(path)

@contextmanager
def capacity_window(path:Path,*,approved=False,services=(),manager=None,safe_to_restore=None):
    """Stop only recorded active services, always attempt every restoration.

    This does not enable, disable, mask or modify any unit. It does not claim
    cleanup survives a host power loss; the durable journal enables recovery.
    """
    if not approved:raise PermissionError('Explicit approval of this service window is required')
    if path.exists():raise FileExistsError('Preserve the earlier window journal')
    services=service_names(services)
    manager=manager or SystemdUser();before={name:manager.state(name) for name in services}
    active=[name for name,state in before.items() if state['ActiveState']=='active']
    state={'schema':1,'before':before,'services_to_stop':active,'phase':'recorded_before_pause','restore_errors':[],
           'unit_configuration_changed':False,'survives_power_loss':False}
    path.parent.mkdir(parents=True,exist_ok=True);journal(path,state)
    try:
        # The finally block also covers a partial stop or a caller exception.
        state['phase']='pausing';journal(path,state);manager.stop(active)
        for name in active:
            if manager.state(name)['ActiveState']!='inactive':raise RuntimeError('Service did not stop: '+name)
        state['phase']='paused';journal(path,state)
        yield state
    finally:
        if safe_to_restore is not None and not safe_to_restore():
            state['phase']='restore_deferred_model_cleanup_unverified';journal(path,state)
            raise ServiceRestoreError('Model cleanup is unverified; services remain paused to prevent overcommit. Inspect '+str(path))
        state['phase']='restoring';journal(path,state)
        for name in active:
            try:manager.start([name])
            except Exception as exc:state['restore_errors'].append({'service':name,'error':str(exc)[:200]})
        state['after']={}
        for name in services:
            try:
                after=manager.state(name);state['after'][name]=after
                if after['ActiveState']!=before[name]['ActiveState'] or after.get('UnitFileState')!=before[name].get('UnitFileState'):
                    state['restore_errors'].append({'service':name,'error':'Running state or unit configuration differs from the saved state'})
            except Exception as exc:state['restore_errors'].append({'service':name,'error':str(exc)[:200]})
        state['phase']='restore_failed' if state['restore_errors'] else 'restored';journal(path,state)
        if state['restore_errors']:raise ServiceRestoreError('Some services were not restored; inspect '+str(path))
