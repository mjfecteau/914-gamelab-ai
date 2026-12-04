"""Start a dedicated loopback PostgreSQL cluster from extracted official packages.

No sudo, service changes or existing-cluster access. Credentials never print.
"""
import argparse
import json
import os
import secrets
import shlex
import subprocess
from pathlib import Path


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--port',type=int,default=9143);parser.add_argument('--execute',action='store_true')
    args=parser.parse_args();root=args.root.resolve();bindir=root/'root/usr/lib/postgresql/16/bin'
    if not args.execute:print(json.dumps({'status':'plan_only','root':str(root),'port':args.port}));return
    if not (bindir/'postgres').is_file():raise SystemExit('Stage official ARM64 Ubuntu packages first')
    config=root/'connection.json';data=root/'data';run=root/'run';run.mkdir(exist_ok=True,mode=0o700)
    env={**os.environ,'LD_LIBRARY_PATH':str(root/'root/usr/lib/aarch64-linux-gnu')}
    if config.exists():
        settings=json.loads(config.read_text())
    else:
        if data.exists():raise SystemExit('Existing cluster without its connection record; reconcile manually')
        password=secrets.token_urlsafe(32)
        pw=run/'init-password';pw.write_text(password);pw.chmod(0o600)
        try:
            subprocess.run([str(bindir/'initdb'),'-D',str(data),'-L',str(root/'root/usr/share/postgresql/16'),
                '--username=gamelab_operator','--auth-local=scram-sha-256','--auth-host=scram-sha-256',
                '--pwfile='+str(pw),'--encoding=UTF8','--no-locale'],check=True,env=env)
        finally:pw.unlink(missing_ok=True)
        settings={'database_url':f'postgresql://gamelab_operator:{password}@127.0.0.1:{args.port}/gamelab',
                  'admin_url':f'postgresql://gamelab_operator:{password}@127.0.0.1:{args.port}/postgres',
                  'service_password':secrets.token_urlsafe(32),'port':args.port}
        config.write_text(json.dumps(settings));config.chmod(0o600)
    lib=root/'root/usr/lib/postgresql/16/lib'
    control=root/'root/usr/share/postgresql/16/extension/vector.control'
    if control.exists():
        value=control.read_text()
        if '$libdir/vector' in value:
            (control.with_suffix('.control.original')).write_text(value)
            control.write_text(value.replace('$libdir/vector',str(lib/'vector')))
    status=subprocess.run([str(bindir/'pg_ctl'),'-D',str(data),'status'],env=env,capture_output=True)
    if status.returncode:
        options=shlex.join(['-h','127.0.0.1','-p',str(settings['port']),'-k',str(run),'-c','shared_buffers=32MB','-c','max_connections=30','-c','dynamic_library_path='+str(lib)])
        subprocess.run([str(bindir/'pg_ctl'),'-D',str(data),'-l',str(root/'postgres.log'),'-o',options,'-w','start'],check=True,env=env)
    import psycopg
    with psycopg.connect(settings['admin_url'],autocommit=True) as db:
        if not db.execute("SELECT datname FROM pg_database WHERE datname='gamelab'").fetchone():db.execute('CREATE DATABASE gamelab')
    print(json.dumps({'status':'local_cluster_ready','port':settings['port'],'credentials':'private connection.json, not printed','system_packages_modified':False}))


if __name__=='__main__':main()
