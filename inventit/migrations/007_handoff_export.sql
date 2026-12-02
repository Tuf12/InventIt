-- Phase 7: Invention Handoff Brief & PDF Export
-- Persists per-invention audience preset toggles and optional handoff Q&A answers.

CREATE TABLE IF NOT EXISTS export_briefs (
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    preset TEXT NOT NULL CHECK (preset IN ('patent_attorney', 'manufacturer', 'full_dossier')),
    sections_json TEXT NOT NULL DEFAULT '{}',
    answers_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (invention_id, preset)
);

CREATE INDEX IF NOT EXISTS idx_export_briefs_invention
    ON export_briefs(invention_id, updated_at DESC);
