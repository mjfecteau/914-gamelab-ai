"""Real PostgreSQL/pgvector + non-owner RLS integration, no BGE inference claim."""
import argparse
import json
import secrets
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.store import Store
from gamelab.retrieval import VectorKnowledge


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--connection-file',type=Path,required=True)
    args=parser.parse_args();settings=json.loads(args.connection_file.read_text());store=Store('outputs/postgres-tests',settings['database_url'])
    with store.connection() as db:
        db.execute('CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)')
        for path in sorted(Path('migrations').glob('*.sql')):
            if path.name.startswith('.'):
                continue
            if not db.execute('SELECT name FROM schema_migrations WHERE name=%s',(path.name,)).fetchone():
                db.execute(path.read_text());db.execute('INSERT INTO schema_migrations VALUES (%s)',(path.name,))
        from psycopg import sql
        if not db.execute("SELECT rolname FROM pg_roles WHERE rolname='gamelab_service'").fetchone():
            db.execute(sql.SQL('CREATE ROLE gamelab_service LOGIN PASSWORD {}').format(sql.Literal(settings['service_password'])))
        db.execute('GRANT USAGE ON SCHEMA public TO gamelab_service')
        db.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO gamelab_service')
        pgversion=db.execute('SELECT version() AS version').fetchone()['version']
        vectorversion=db.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()['extversion']
    suffix=secrets.token_hex(5);ta,tb='pg-a-'+suffix,'pg-b-'+suffix
    store.create_project(ta,{'name':'tenant A'});store.create_project(tb,{'name':'tenant B'})
    service_url=f"postgresql://gamelab_service:{settings['service_password']}@127.0.0.1:{settings['port']}/gamelab"
    service=Store('outputs/postgres-tests',service_url,initialize=False)
    assert len(service.projects(ta))==1 and len(service.projects(tb))==1
    with service.connection() as db:
        assert db.execute('SELECT id FROM projects').fetchall()==[],'RLS exposed rows without tenant context'
    with service.connection(ta) as db:
        assert db.execute('SELECT id FROM projects WHERE tenant=%s',(tb,)).fetchall()==[],'RLS tenant crossover'
    ka=store.add_knowledge(ta,{'text':'Repeated score defect','evidence':['owned-report.json']},'verified')
    store.add_knowledge(tb,{'text':'Private tenant B fact','evidence':['other-report.json']},'verified')
    class FixtureEmbeddings:
        model='deterministic-test-fixture-1024'
        def embed(self,texts):return [[1.0]+[0.0]*1023 for _ in texts]
    vectors=VectorKnowledge(service,FixtureEmbeddings());indexed=vectors.index(ta);found=vectors.search(ta,'score defect')
    assert indexed['indexed']==1 and len(found)==1 and found[0]['record']['id']==ka
    result={'status':'passed','postgres':pgversion,'pgvector':vectorversion,
        'checks':['real relational persistence','tenant-scoped Store','non-owner RLS default deny','non-owner cross-tenant denial','1024-dimensional vector index','cosine retrieval with tenant scope'],
        'embedding_provider':'deterministic test fixture; BGE endpoint not installed','credentials_logged':False}
    Path('outputs/postgres-integration.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


if __name__=='__main__':main()
