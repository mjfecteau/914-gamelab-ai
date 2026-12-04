"""Explicit PostgreSQL migration; never searches for unrelated databases."""
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.store import Store

store=Store()
if not store.postgres:raise SystemExit('Set GAMELAB_DATABASE_URL to the dedicated GameLab PostgreSQL database first')
with store.connection() as db:
    db.execute('CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)')
    for path in sorted(Path('migrations').glob('*.sql')):
        if path.name.startswith('.'):
            continue
        if db.execute('SELECT name FROM schema_migrations WHERE name=%s',(path.name,)).fetchone():continue
        db.execute(path.read_text())
        db.execute('INSERT INTO schema_migrations VALUES (%s)',(path.name,))
        print('Applied',path.name)
