-- Phase 6: R&D Co-Engineer Workshop (Brain 3 — Closed-Loop Design & Dial-In)
-- Scoped per invention, holding technical DFM discussions, trade-off evaluations, and comparative option candidates.
-- Strictly isolated from Brain 1's messages table.

CREATE TABLE IF NOT EXISTS rd_messages (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('inventor', 'ember', 'recall', 'system')),
    content TEXT NOT NULL,
    options_json TEXT NOT NULL DEFAULT '[]',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rd_messages_invention_created
    ON rd_messages(invention_id, created_at ASC);
