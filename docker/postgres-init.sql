-- Extensions required by the schema. btree_gist backs the appointments
-- exclusion constraint (scheduling.md); vector backs knowledge_chunks (rag.md).
-- Migrations also create these with IF NOT EXISTS, but doing it here means a
-- fresh dev container is ready before the first `alembic upgrade`.
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS vector;
