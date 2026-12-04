-- Operator migration, applied to the configured GameLab PostgreSQL database only.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS knowledge_vectors (
  id TEXT NOT NULL,
  tenant TEXT NOT NULL,
  model TEXT NOT NULL,
  source_sha256 TEXT NOT NULL,
  embedding vector(1024) NOT NULL,
  PRIMARY KEY (tenant, id, model)
);
CREATE INDEX IF NOT EXISTS knowledge_vectors_hnsw ON knowledge_vectors USING hnsw (embedding vector_cosine_ops);
-- Control-plane queries also enforce tenant. RLS is defense in depth for a separate non-owner role.
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE campaigns ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_vectors ENABLE ROW LEVEL SECURITY;
-- Do not use a database owner or BYPASSRLS role for public-facing production traffic.
CREATE POLICY tenant_projects ON projects USING (tenant = current_setting('gamelab.tenant', true)) WITH CHECK (tenant = current_setting('gamelab.tenant', true));
CREATE POLICY tenant_campaigns ON campaigns USING (tenant = current_setting('gamelab.tenant', true)) WITH CHECK (tenant = current_setting('gamelab.tenant', true));
CREATE POLICY tenant_knowledge ON knowledge USING (tenant = current_setting('gamelab.tenant', true)) WITH CHECK (tenant = current_setting('gamelab.tenant', true));
CREATE POLICY tenant_vectors ON knowledge_vectors USING (tenant = current_setting('gamelab.tenant', true)) WITH CHECK (tenant = current_setting('gamelab.tenant', true));
