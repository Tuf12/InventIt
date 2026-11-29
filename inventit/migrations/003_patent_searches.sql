-- Track outbound SerpApi patent search requests and enforce contest search limits
CREATE TABLE IF NOT EXISTS patent_searches (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    spec_version INTEGER NOT NULL DEFAULT 1,
    query TEXT NOT NULL,
    result_count INTEGER NOT NULL DEFAULT 0,
    provider TEXT NOT NULL DEFAULT 'google_patents_serpapi',
    status TEXT NOT NULL CHECK (status IN ('succeeded', 'failed', 'cached', 'limit_reached')),
    error_message TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_patent_searches_invention
    ON patent_searches(invention_id, created_at DESC);
