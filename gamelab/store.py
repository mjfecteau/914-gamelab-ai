from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .domain import now

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, tenant TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, tenant TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS campaigns (id TEXT PRIMARY KEY, tenant TEXT NOT NULL, project_id TEXT NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL, lease DOUBLE PRECISION NOT NULL DEFAULT 0, body TEXT NOT NULL, result TEXT);
CREATE TABLE IF NOT EXISTS knowledge (id TEXT PRIMARY KEY, tenant TEXT NOT NULL, state TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (id TEXT PRIMARY KEY, tenant TEXT NOT NULL, created TEXT NOT NULL, event TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS model_benchmarks (id TEXT PRIMARY KEY, tenant TEXT NOT NULL, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS campaign_tenant ON campaigns(tenant, created);
CREATE INDEX IF NOT EXISTS knowledge_tenant ON knowledge(tenant, state);
"""


class Store:
    def __init__(self, root: Path | str | None = None, database_url: str | None = None, initialize: bool | None = None):
        self.root = Path(root or os.environ.get("GAMELAB_DATA", "data")).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.database_url = database_url or os.environ.get("GAMELAB_DATABASE_URL", "")
        self.postgres = self.database_url.startswith("postgres")
        if initialize is None:
            initialize = os.getenv("GAMELAB_INITIALIZE_SCHEMA", "1") == "1"
        if initialize:
            with self.connection() as db:
                for sql in SCHEMA.split(";"):
                    if sql.strip():
                        self.execute(db, sql)
        if not self.postgres:
            os.chmod(self.root / "gamelab.sqlite3", 0o600)

    @contextmanager
    def connection(self, tenant=None):
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row
            db = psycopg.connect(self.database_url, row_factory=dict_row)
            if tenant is not None:
                db.execute("SELECT set_config('gamelab.tenant', %s, true)", (tenant,))
        else:
            db = sqlite3.connect(self.root / "gamelab.sqlite3", timeout=30)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def execute(self, db, sql, args=()):
        return db.execute(sql.replace("?", "%s") if self.postgres else sql, args)

    def audit(self, tenant: str, event: str, body: dict):
        with self.connection(tenant) as db:
            self.execute(db, "INSERT INTO audit VALUES (?,?,?,?,?)", (secrets.token_hex(12), tenant, now(), event, json.dumps(body)))

    def create_project(self, tenant: str, body: dict) -> dict:
        value = {**body, "id": secrets.token_hex(12), "created": now()}
        with self.connection(tenant) as db:
            self.execute(db, "INSERT INTO projects VALUES (?,?,?)", (value["id"], tenant, json.dumps(value)))
        self.audit(tenant, "project.created", {"id": value["id"]})
        return value

    def projects(self, tenant):
        with self.connection(tenant) as db:
            return [json.loads(r["body"]) for r in self.execute(db, "SELECT body FROM projects WHERE tenant=?", (tenant,))]

    def enqueue(self, tenant, project_id, spec):
        if project_id not in {p["id"] for p in self.projects(tenant)}:
            raise ValueError("Project not found")
        run_id = secrets.token_hex(12)
        with self.connection(tenant) as db:
            self.execute(db, "INSERT INTO campaigns (id,tenant,project_id,status,created,body) VALUES (?,?,?,?,?,?)",
                         (run_id, tenant, project_id, "queued", now(), json.dumps(spec)))
        self.audit(tenant, "campaign.queued", {"id": run_id})
        return run_id

    def campaigns(self, tenant, run_id=None):
        with self.connection(tenant) as db:
            query = "SELECT * FROM campaigns WHERE tenant=?"
            args = [tenant]
            if run_id:
                query += " AND id=?"
                args.append(run_id)
            rows = self.execute(db, query + " ORDER BY created DESC", args).fetchall()
            return [{"id": r["id"], "project_id": r["project_id"], "status": r["status"], "created": r["created"],
                     "spec": json.loads(r["body"]), "result": json.loads(r["result"]) if r["result"] else None} for r in rows]

    def claim(self):
        with self.connection() as db:
            if not self.postgres:
                db.execute("BEGIN IMMEDIATE")
            # Expired leases require reconciliation, not automatic duplicate execution.
            self.execute(db, "UPDATE campaigns SET status='interrupted' WHERE status='running' AND lease<?", (time.time(),))
            sql = "SELECT * FROM campaigns WHERE status='queued' ORDER BY created LIMIT 1"
            if self.postgres:
                sql += " FOR UPDATE SKIP LOCKED"
            row = self.execute(db, sql).fetchone()
            if not row:
                return None
            self.execute(db, "UPDATE campaigns SET status='running',lease=? WHERE id=?", (time.time() + 1800, row["id"]))
            return {"id": row["id"], "tenant": row["tenant"], "spec": json.loads(row["body"])}

    def finish(self, tenant, run_id, result, status="completed"):
        with self.connection(tenant) as db:
            self.execute(db, "UPDATE campaigns SET status=?,result=?,lease=0 WHERE tenant=? AND id=?",
                         (status, json.dumps(result), tenant, run_id))
        self.audit(tenant, "campaign." + status, {"id": run_id})

    def add_knowledge(self, tenant, body, state="quarantined"):
        if state not in {"quarantined", "verified", "false_positive", "fixed"}:
            raise ValueError("Invalid knowledge state")
        if state in {"verified", "fixed"} and not body.get("evidence"):
            raise ValueError("Verified knowledge requires evidence")
        key = body.get("id") or secrets.token_hex(12)
        with self.connection(tenant) as db:
            self.execute(db, "INSERT INTO knowledge VALUES (?,?,?,?) ON CONFLICT(id) DO NOTHING",
                         (key, tenant, state, json.dumps({**body, "id": key})))
        return key

    def knowledge(self, tenant, query="", include_quarantine=False):
        with self.connection(tenant) as db:
            rows = self.execute(db, "SELECT state,body FROM knowledge WHERE tenant=? ORDER BY id", (tenant,)).fetchall()
        terms = query.casefold().split()
        found = []
        for r in rows:
            if r["state"] == "quarantined" and not include_quarantine:
                continue
            body = json.loads(r["body"])
            text = json.dumps(body).casefold()
            if not terms or all(t in text for t in terms):
                found.append({**body, "state": r["state"]})
        return found[:100]

    def review_knowledge(self, tenant, key, state, evidence, reviewer):
        if state not in {"verified", "false_positive", "fixed"} or not evidence:
            raise ValueError("Review needs a valid state and source evidence")
        with self.connection(tenant) as db:
            row = self.execute(db, "SELECT body FROM knowledge WHERE tenant=? AND id=?", (tenant, key)).fetchone()
            if not row:
                raise ValueError("Knowledge not found")
            body = json.loads(row["body"])
            body.update(evidence=evidence, reviewed_by=reviewer, reviewed_at=now())
            self.execute(db, "UPDATE knowledge SET state=?,body=? WHERE tenant=? AND id=?", (state, json.dumps(body), tenant, key))
        self.audit(tenant, "knowledge.reviewed", {"id": key, "state": state, "reviewer": reviewer})
