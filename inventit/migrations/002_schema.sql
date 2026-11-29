-- Phase 1 durable schema: inventions, chat, 4-block live spec, hybrid memory,
-- comparison cards, video walkthroughs, viability verdict reports, assessments, and usage ledger.

CREATE TABLE IF NOT EXISTS inventions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    starter_sentence TEXT NOT NULL,
    spec_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_inventions_updated
    ON inventions(updated_at DESC);

-- Persistent per-invention chat thread
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('inventor', 'ember', 'recall', 'video', 'system')),
    content TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_invention_created
    ON messages(invention_id, created_at ASC);

-- Four-block Live Spec ("What Ember Understands")
CREATE TABLE IF NOT EXISTS spec_entries (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    block TEXT NOT NULL CHECK (block IN (
        'concept_mechanism',
        'how_it_differs',
        'key_constraints',
        'rejected_paths'
    )),
    status TEXT NOT NULL CHECK (status IN ('confirmed', 'proposed', 'rejected')),
    text TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    target_entry_id TEXT REFERENCES spec_entries(id) ON DELETE SET NULL,
    source TEXT NOT NULL DEFAULT 'inventor',
    spec_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_spec_entries_invention_block
    ON spec_entries(invention_id, block, status, created_at ASC);

-- Atomic concept-holding memory records (docs/invention-memory.md)
CREATE TABLE IF NOT EXISTS memory_items (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN (
        'distinction',
        'rejection',
        'drift_correction',
        'rationale',
        'video_grounding'
    )),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'superseded')),
    summary_text TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    source_type TEXT NOT NULL,
    spec_entry_id TEXT REFERENCES spec_entries(id) ON DELETE SET NULL,
    asset_id TEXT,
    created_version INTEGER NOT NULL,
    superseded_version INTEGER,
    superseded_by_id TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memory_items_lookup
    ON memory_items(invention_id, status, kind);
CREATE INDEX IF NOT EXISTS idx_memory_items_spec_entry
    ON memory_items(spec_entry_id) WHERE spec_entry_id IS NOT NULL;

-- 768-d local nomic-embed-text vectors via sqlite-vec
CREATE VIRTUAL TABLE IF NOT EXISTS vec_memory_items USING vec0(
    memory_id TEXT PRIMARY KEY,
    invention_id TEXT PARTITION KEY,
    embedding float[768]
);

-- Exact mechanical terms, dimensions, materials, coined part names
CREATE VIRTUAL TABLE IF NOT EXISTS fts_memory_items USING fts5(
    memory_id UNINDEXED,
    invention_id UNINDEXED,
    kind UNINDEXED,
    summary_text,
    tokenize = 'porter unicode61'
);

-- Isolated external evidence (prior art patents & verified-URL market products)
CREATE TABLE IF NOT EXISTS comparison_cards (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('patent', 'product')),
    external_id_or_url TEXT NOT NULL,
    title TEXT NOT NULL,
    shared_function TEXT NOT NULL DEFAULT '',
    how_invention_differs TEXT NOT NULL DEFAULT '',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    created_version INTEGER NOT NULL DEFAULT 1,
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_comparison_cards_invention
    ON comparison_cards(invention_id, kind, archived);

-- Older chat exchanges vector index per invention
CREATE VIRTUAL TABLE IF NOT EXISTS vec_conversation_turns USING vec0(
    turn_id TEXT PRIMARY KEY,
    invention_id TEXT PARTITION KEY,
    embedding float[768]
);

-- Draw-first sketch sheets & spoken walkthrough MP4 assets
CREATE TABLE IF NOT EXISTS video_assets (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    source_kind TEXT NOT NULL CHECK (source_kind IN ('walkthrough', 'upload')),
    raw_path TEXT,
    edited_path TEXT,
    duration_sec REAL,
    estimated_input_tokens INTEGER,
    views_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'ready', 'watched', 'failed')),
    error_detail TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_video_assets_invention
    ON video_assets(invention_id, created_at DESC);

-- Structured Viability Verdict section cards
CREATE TABLE IF NOT EXISTS verdict_reports (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    section TEXT NOT NULL CHECK (section IN (
        'patents',
        'market_bloat',
        'ease_and_troubles',
        'who_needs_it'
    )),
    status TEXT NOT NULL DEFAULT 'idle' CHECK (status IN ('idle', 'running', 'succeeded', 'failed')),
    summary_text TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    spec_version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    UNIQUE(invention_id, section)
);

-- Two-pass Challenged Potential Score history (docs/rating.md)
CREATE TABLE IF NOT EXISTS assessments (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    potential_score REAL,
    confidence REAL NOT NULL DEFAULT 0.0,
    is_preliminary INTEGER NOT NULL DEFAULT 1,
    verdict_label TEXT NOT NULL DEFAULT '',
    strongest_attribute TEXT NOT NULL DEFAULT '',
    biggest_risk TEXT NOT NULL DEFAULT '',
    critical_unknown TEXT NOT NULL DEFAULT '',
    next_action TEXT NOT NULL DEFAULT '',
    criteria_json TEXT NOT NULL DEFAULT '{}',
    previous_score REAL,
    moved_criterion TEXT,
    spec_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assessments_invention_created
    ON assessments(invention_id, created_at DESC);

-- Token-accurate Muse Ember usage ledger
CREATE TABLE IF NOT EXISTS usage_events (
    id TEXT PRIMARY KEY,
    invention_id TEXT REFERENCES inventions(id) ON DELETE SET NULL,
    step_kind TEXT NOT NULL,
    model TEXT NOT NULL,
    response_id TEXT,
    input_tokens INTEGER,
    cached_tokens INTEGER,
    output_tokens INTEGER,
    reasoning_tokens INTEGER,
    cost_usd REAL,
    status TEXT NOT NULL CHECK (status IN ('succeeded', 'failed', 'unknown_usage')),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_usage_events_created
    ON usage_events(created_at DESC);
