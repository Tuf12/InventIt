-- Phase 5: Portfolio relative ranking calibration & isolated macro strategy chat.
-- Reads only finalized dossiers; never mixes per-invention chat threads or unaccepted proposals.

CREATE TABLE IF NOT EXISTS portfolio_rankings (
    invention_id TEXT PRIMARY KEY REFERENCES inventions(id) ON DELETE CASCADE,
    effective_rank INTEGER NOT NULL,
    baseline_rank INTEGER NOT NULL,
    rank_delta INTEGER NOT NULL DEFAULT 0,
    priority_adjustment REAL NOT NULL DEFAULT 0.0,
    effective_priority_score REAL NOT NULL,
    patent_freedom_label TEXT NOT NULL DEFAULT '',
    build_complexity_label TEXT NOT NULL DEFAULT '',
    market_crowding_label TEXT NOT NULL DEFAULT '',
    calibration_rationale TEXT NOT NULL DEFAULT '',
    cohort_mode TEXT NOT NULL DEFAULT 'neighborhood',
    cohort_takeaway TEXT NOT NULL DEFAULT '',
    compared_against_json TEXT NOT NULL DEFAULT '[]',
    assessed_score_snapshot REAL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_portfolio_rankings_effective
    ON portfolio_rankings(effective_rank ASC);

CREATE TABLE IF NOT EXISTS portfolio_messages (
    id TEXT PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('inventor', 'ember')),
    content TEXT NOT NULL,
    cohort_ids_json TEXT NOT NULL DEFAULT '[]',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_portfolio_messages_created
    ON portfolio_messages(created_at ASC);
