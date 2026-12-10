PRAGMA foreign_keys = ON;

-- V2：状态显示名与业务类别分开存储；自定义状态单独记账
CREATE TABLE IF NOT EXISTS applications (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    uid               TEXT NOT NULL UNIQUE,
    company           TEXT NOT NULL DEFAULT '',
    company_norm      TEXT NOT NULL DEFAULT '',
    position          TEXT NOT NULL DEFAULT '',
    position_norm     TEXT NOT NULL DEFAULT '',
    status_code       TEXT NOT NULL DEFAULT 'applied',
    status_raw        TEXT NOT NULL DEFAULT '',
    status_label      TEXT NOT NULL DEFAULT '',
    status_category   TEXT NOT NULL DEFAULT 'waiting',
    status_valid      INTEGER NOT NULL DEFAULT 1,
    applied_date      TEXT,
    status_start_date TEXT,
    status_date_known INTEGER NOT NULL DEFAULT 1,
    row_index         INTEGER NOT NULL DEFAULT 0,
    excel_link        TEXT NOT NULL DEFAULT '',
    note              TEXT NOT NULL DEFAULT '',
    first_seen_at     TEXT NOT NULL DEFAULT '',
    last_synced_at    TEXT NOT NULL DEFAULT '',
    is_present        INTEGER NOT NULL DEFAULT 1,
    created_at        TEXT NOT NULL DEFAULT '',
    updated_at        TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_app_company_norm ON applications (company_norm);
CREATE INDEX IF NOT EXISTS idx_app_present ON applications (is_present);

CREATE TABLE IF NOT EXISTS status_history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications (id) ON DELETE CASCADE,
    status_code    TEXT NOT NULL,
    status_label   TEXT NOT NULL DEFAULT '',
    started_at     TEXT NOT NULL,
    ended_at       TEXT,
    source         TEXT NOT NULL DEFAULT 'excel',
    confidence     TEXT NOT NULL DEFAULT 'exact',
    created_at     TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_history_app ON status_history (application_id, started_at);

CREATE TABLE IF NOT EXISTS custom_statuses (
    label        TEXT PRIMARY KEY,
    category     TEXT NOT NULL DEFAULT 'other',
    created_at   TEXT NOT NULL DEFAULT '',
    last_used_at TEXT NOT NULL DEFAULT '',
    use_count    INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS field_overrides (
    application_id INTEGER NOT NULL REFERENCES applications (id) ON DELETE CASCADE,
    field          TEXT NOT NULL,
    value          TEXT,
    updated_at     TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (application_id, field)
);

CREATE TABLE IF NOT EXISTS link_cache (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company_norm    TEXT NOT NULL UNIQUE,
    company         TEXT NOT NULL DEFAULT '',
    url             TEXT NOT NULL DEFAULT '',
    page_type       TEXT NOT NULL DEFAULT '',
    source          TEXT NOT NULL DEFAULT 'search',
    status          TEXT NOT NULL DEFAULT 'verified',
    score           INTEGER NOT NULL DEFAULT 0,
    http_status     INTEGER,
    verified_at     TEXT,
    last_checked_at TEXT,
    fail_count      INTEGER NOT NULL DEFAULT 0,
    candidates_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS link_probe_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    company_norm TEXT NOT NULL DEFAULT '',
    url          TEXT NOT NULL DEFAULT '',
    kind         TEXT NOT NULL DEFAULT 'verify',
    http_status  INTEGER,
    result       TEXT NOT NULL DEFAULT '',
    at           TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sync_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL DEFAULT 'manual',
    started_at   TEXT NOT NULL DEFAULT '',
    finished_at  TEXT NOT NULL DEFAULT '',
    rows_total   INTEGER NOT NULL DEFAULT 0,
    rows_changed INTEGER NOT NULL DEFAULT 0,
    ok           INTEGER NOT NULL DEFAULT 1,
    message      TEXT NOT NULL DEFAULT ''
);
