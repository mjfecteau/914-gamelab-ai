from __future__ import annotations

import json

from .domain import digest
from .models import BGEEmbeddings


class VectorKnowledge:
    def __init__(self, store, provider=None):
        if not store.postgres:
            raise ValueError("Vector retrieval requires PostgreSQL + pgvector; lexical search is available in local SQLite mode")
        self.store = store
        self.provider = provider or BGEEmbeddings()

    def index(self, tenant):
        rows = [r for r in self.store.knowledge(tenant) if r["state"] in {"verified", "fixed"}]
        if not rows:
            return {"indexed": 0}
        texts = [json.dumps(r, ensure_ascii=False) for r in rows]
        vectors = self.provider.embed(texts)
        with self.store.connection() as db:
            self.store.execute(db, "SELECT set_config('gamelab.tenant', ?, true)", (tenant,))
            for row, text, vector in zip(rows, texts, vectors):
                self.store.execute(db, "INSERT INTO knowledge_vectors (id,tenant,model,source_sha256,embedding) VALUES (?,?,?,?,?::vector) ON CONFLICT(tenant,id,model) DO UPDATE SET source_sha256=excluded.source_sha256,embedding=excluded.embedding",
                                   (row["id"], tenant, self.provider.model, digest(text), str(vector)))
        return {"indexed": len(rows), "model": self.provider.model}

    def search(self, tenant, query, limit=10):
        vector = self.provider.embed([query])[0]
        with self.store.connection() as db:
            self.store.execute(db, "SELECT set_config('gamelab.tenant', ?, true)", (tenant,))
            rows = self.store.execute(db, "SELECT k.body,1-(v.embedding <=> ?::vector) AS similarity FROM knowledge_vectors v JOIN knowledge k ON k.id=v.id AND k.tenant=v.tenant WHERE v.tenant=? AND v.model=? AND k.state IN ('verified','fixed') ORDER BY v.embedding <=> ?::vector LIMIT ?",
                                      (str(vector), tenant, self.provider.model, str(vector), min(50, max(1, limit)))).fetchall()
        return [{"record": json.loads(r["body"]), "similarity": r["similarity"]} for r in rows]
