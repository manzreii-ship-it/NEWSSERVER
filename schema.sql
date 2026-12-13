CREATE TABLE IF NOT EXISTS collected_data (
    id BIGSERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    url TEXT,
    description TEXT,
    category TEXT NOT NULL,
    source TEXT NOT NULL,
    published_at TIMESTAMPTZ,
    content_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS doi TEXT;

CREATE TABLE IF NOT EXISTS scraping_checkpoints (
    source TEXT NOT NULL,
    category TEXT NOT NULL,
    keyword TEXT NOT NULL DEFAULT '',
    last_batch BIGINT DEFAULT 0,
    last_cursor TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (source, category, keyword)
);

CREATE TABLE IF NOT EXISTS scraping_jobs (
    id BIGSERIAL PRIMARY KEY,
    target BIGINT NOT NULL,
    new_data BIGINT DEFAULT 0,
    duplicates BIGINT DEFAULT 0,
    failures BIGINT DEFAULT 0,
    status TEXT DEFAULT 'QUEUED',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS scraping_logs (
    id BIGSERIAL PRIMARY KEY,
    job_id BIGINT,
    batch_number BIGINT,
    new_data BIGINT,
    duplicates BIGINT,
    failures BIGINT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_collected_category ON collected_data(category);
CREATE INDEX IF NOT EXISTS idx_collected_created ON collected_data(created_at);
