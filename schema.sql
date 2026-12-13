CREATE TABLE IF NOT EXISTS collected_data (
 id BIGSERIAL PRIMARY KEY, title TEXT NOT NULL, url TEXT, description TEXT,
 category TEXT NOT NULL, source TEXT NOT NULL, published_at TIMESTAMPTZ,
 content_hash TEXT NOT NULL UNIQUE, created_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS doi TEXT;
ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS canonical_url TEXT;
ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS rss_guid TEXT;
ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS rss_feed_url TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_collected_rss_guid_feed
 ON collected_data(rss_feed_url, rss_guid)
 WHERE rss_guid IS NOT NULL AND rss_feed_url IS NOT NULL;
CREATE TABLE IF NOT EXISTS scraping_checkpoints (
 source TEXT NOT NULL, category TEXT NOT NULL, keyword TEXT NOT NULL DEFAULT '',
 last_batch BIGINT DEFAULT 0, last_cursor TEXT, updated_at TIMESTAMPTZ DEFAULT NOW(),
 PRIMARY KEY(source,category,keyword)
);
CREATE TABLE IF NOT EXISTS scraping_jobs (
 id BIGSERIAL PRIMARY KEY, target BIGINT NOT NULL, new_data BIGINT DEFAULT 0,
 duplicates BIGINT DEFAULT 0, failures BIGINT DEFAULT 0, status TEXT DEFAULT 'QUEUED', created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS scraping_logs (
 id BIGSERIAL PRIMARY KEY, job_id BIGINT, batch_number BIGINT, new_data BIGINT,
 duplicates BIGINT, failures BIGINT, created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS source_status_logs (
 id BIGSERIAL PRIMARY KEY, job_id BIGINT, source TEXT NOT NULL, category TEXT NOT NULL,
 status TEXT NOT NULL, message TEXT DEFAULT '', elapsed_ms BIGINT DEFAULT 0,
 scanned BIGINT DEFAULT 0, new_data BIGINT DEFAULT 0, created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_collected_category ON collected_data(category);
CREATE INDEX IF NOT EXISTS idx_collected_created ON collected_data(created_at);
CREATE INDEX IF NOT EXISTS idx_collected_doi_lower ON collected_data(LOWER(doi)) WHERE doi IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_collected_url_lower ON collected_data(LOWER(url)) WHERE url IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_source_status_job ON source_status_logs(job_id,created_at);

ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS normalized_url TEXT;
ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS normalized_doi TEXT;
ALTER TABLE collected_data ADD COLUMN IF NOT EXISTS title_date_key TEXT;
CREATE INDEX IF NOT EXISTS idx_collected_normalized_url ON collected_data(normalized_url) WHERE normalized_url IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_collected_normalized_doi ON collected_data(normalized_doi) WHERE normalized_doi IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_collected_title_date_key ON collected_data(title_date_key) WHERE title_date_key IS NOT NULL;
