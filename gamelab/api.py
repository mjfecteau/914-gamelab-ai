from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .domain import CampaignSpec
from .models import registry
from .security import SecurityError, check_password, hash_password, resolve_target, safe_artifact, target_catalog, token_hash
from .store import Store


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=12, max_length=256)


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    repository: str | None = Field(default=None, max_length=300)


class CampaignInput(BaseModel):
    project_id: str
    target_id: str
    persona: str = "explorer"
    seed: int = 914
    steps: int = Field(default=24, ge=0, le=300)
    width: int = Field(default=1280, ge=320, le=3840)
    height: int = Field(default=800, ge=320, le=2160)
    strategy: str = "deterministic"


class Review(BaseModel):
    state: str
    evidence: list[str] = Field(min_length=1, max_length=20)


def create_app(store: Store | None = None):
    store = store or Store()
    rate_limits = defaultdict(deque)

    @asynccontextmanager
    async def lifespan(app):
        worker = None
        if os.getenv("GAMELAB_WORKER") == "1":
            worker = subprocess.Popen([sys.executable, "-m", "gamelab", "worker"], cwd=Path(__file__).resolve().parent.parent)
        yield
        if worker:
            worker.terminate()
            try:
                worker.wait(timeout=10)
            except subprocess.TimeoutExpired:
                worker.kill(); worker.wait()

    app = FastAPI(title="914 GameLab AI", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    def limit(request):
        key = request.client.host if request.client else "unknown"
        recent = rate_limits[key]
        while recent and recent[0] < time.time() - 60:
            recent.popleft()
        if len(recent) >= 10:
            raise HTTPException(429, "Too many authentication attempts; wait one minute")
        recent.append(time.time())

    def user(authorization: str | None = Header(default=None)):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "Sign in required")
        token = token_hash(authorization[7:])
        with store.connection() as db:
            row = store.execute(db, "SELECT u.id,u.tenant,u.email,u.role FROM users u JOIN sessions s ON u.id=s.user_id WHERE s.token=? AND s.expires>?", (token, time.time())).fetchone()
        if not row:
            raise HTTPException(401, "Session expired")
        return dict(row)

    def issue_session(uid):
        token = secrets.token_urlsafe(32)
        with store.connection() as db:
            store.execute(db, "DELETE FROM sessions WHERE expires<?", (time.time(),))
            store.execute(db, "INSERT INTO sessions VALUES (?,?,?)", (token_hash(token), uid, time.time()+28800))
        return {"token": token, "expires_in": 28800}

    @app.get("/api/health")
    def health():
        return {"status": "ok", "brand": "Developed by 914 Labs", "mode": "local_first_party_preview", "customer_execution": False,
                "payments": "disabled", "database": "postgresql" if store.postgres else "sqlite_local",
                "worker_enabled": os.getenv("GAMELAB_WORKER") == "1"}

    @app.post("/api/register", status_code=201)
    def register(body: Credentials, request: Request):
        limit(request)
        if request.client and request.client.host not in {"127.0.0.1", "::1", "testclient"}:
            raise HTTPException(403, "Local account creation requires loopback access")
        email = body.email.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise HTTPException(422, "Enter a valid email")
        uid, tenant = secrets.token_hex(12), secrets.token_hex(12)
        with store.connection() as db:
            if store.execute(db, "SELECT id FROM users WHERE email=?", (email,)).fetchone():
                raise HTTPException(409, "Account already exists")
            store.execute(db, "INSERT INTO users VALUES (?,?,?,?,?)", (uid, tenant, email, hash_password(body.password), "owner"))
        store.audit(tenant, "account.created", {"user_id": uid})
        return issue_session(uid)

    @app.post("/api/login")
    def login(body: Credentials, request: Request):
        limit(request)
        with store.connection() as db:
            row = store.execute(db, "SELECT * FROM users WHERE email=?", (body.email.strip().lower(),)).fetchone()
        valid = check_password(body.password, row["password"] if row else "00"*16 + ":" + "00"*32)
        if not row or not valid:
            raise HTTPException(401, "Invalid email or password")
        return issue_session(row["id"])

    @app.post("/api/logout")
    def logout(identity=Depends(user), authorization: str = Header()):
        with store.connection() as db:
            store.execute(db, "DELETE FROM sessions WHERE token=?", (token_hash(authorization[7:]),))
        return {"status": "signed_out"}

    @app.get("/api/me")
    def me(identity=Depends(user)):
        return {"email": identity["email"], "role": identity["role"]}

    @app.get("/api/projects")
    def projects(identity=Depends(user)):
        return store.projects(identity["tenant"])

    @app.post("/api/projects", status_code=201)
    def add_project(body: ProjectInput, identity=Depends(user)):
        return store.create_project(identity["tenant"], body.model_dump())

    @app.get("/api/targets")
    def targets(identity=Depends(user)):
        return [{"id": t["id"], "game": t["game"], "version": t["version"], "status": t.get("status", "registered")}
                for t in target_catalog().get("targets", []) if t.get("trusted_first_party")]

    @app.post("/api/campaigns", status_code=202)
    def campaign(body: CampaignInput, identity=Depends(user)):
        try:
            target = resolve_target(body.target_id)
            raw = {**target.get("spec", {}), "game": target["game"], "version": target["version"], "url": target["url"],
                   "target_id": body.target_id, **body.model_dump(exclude={"target_id", "project_id"})}
            spec = CampaignSpec.model_validate(raw)
            pending = [c for c in store.campaigns(identity["tenant"]) if c["status"] in {"queued", "running"}]
            if len(pending) >= 4:
                raise HTTPException(429, "Maximum four active local campaigns")
            run_id = store.enqueue(identity["tenant"], body.project_id, spec.model_dump(mode="json"))
        except (ValueError, SecurityError) as error:
            raise HTTPException(422, str(error)) from error
        return {"id": run_id, "status": "queued", "worker_enabled": os.getenv("GAMELAB_WORKER") == "1"}

    @app.get("/api/campaigns")
    def campaigns(identity=Depends(user)):
        return store.campaigns(identity["tenant"])

    def owned_run(run_id, identity):
        rows = store.campaigns(identity["tenant"], run_id)
        if not rows:
            raise HTTPException(404, "Campaign not found")
        return rows[0]

    @app.get("/api/campaigns/{run_id}")
    def details(run_id: str, identity=Depends(user)):
        campaign = owned_run(run_id, identity)
        progress = store.root / "runs" / run_id / "progress.json"
        if progress.is_file():
            campaign["progress"] = json.loads(progress.read_text())
        return campaign

    @app.get("/api/campaigns/{run_id}/artifacts/{relative:path}")
    def artifact(run_id: str, relative: str, identity=Depends(user)):
        owned_run(run_id, identity)
        try:
            path = safe_artifact(store.root / "runs" / run_id, relative)
        except SecurityError:
            raise HTTPException(404, "Artifact not found")
        if path.suffix.lower() not in {".png", ".jpg", ".webm", ".json", ".md", ".zip"}:
            raise HTTPException(403, "Artifact type is not served")
        return FileResponse(path, filename=path.name if path.suffix in {".md", ".json", ".zip"} else None)

    @app.get("/api/knowledge")
    def knowledge(q: str = "", quarantine: bool = False, identity=Depends(user)):
        return store.knowledge(identity["tenant"], q[:200], quarantine)

    @app.post("/api/knowledge/{key}/review")
    def review(key: str, body: Review, identity=Depends(user)):
        if identity["role"] != "owner":
            raise HTTPException(403, "Owner review required")
        try:
            store.review_knowledge(identity["tenant"], key, body.state, body.evidence, identity["id"])
        except ValueError as error:
            raise HTTPException(422, str(error))
        return {"status": body.state}

    @app.get("/api/models")
    def models(identity=Depends(user)):
        return registry()

    @app.get("/api/usage")
    def usage(identity=Depends(user)):
        runs = store.campaigns(identity["tenant"])
        measured = [c["result"]["usage"] for c in runs if c.get("result") and "usage" in c["result"]]
        return {"campaigns": len(runs), "wall_seconds": sum(u["wall_seconds"] for u in measured),
                "evidence_bytes": sum(u["evidence_bytes"] for u in measured), "gpu_seconds": None,
                "charges_enabled": False, "cost_usd": None, "cost_status": "Not configured"}

    @app.get("/")
    def index():
        return FileResponse(Path(__file__).resolve().parent.parent / "dashboard/index.html")

    app.mount("/assets", StaticFiles(directory=Path(__file__).resolve().parent.parent / "dashboard"), name="assets")
    return app
