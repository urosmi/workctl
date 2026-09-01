-- workctl index schema (spec §10).
--
-- Derived and disposable. `work rebuild` must reproduce every row here from the
-- markdown files plus counters.toml alone. Nothing in this database is
-- authoritative.

CREATE TABLE IF NOT EXISTS files (
    path      TEXT PRIMARY KEY,
    area      TEXT NOT NULL,
    mtime     REAL NOT NULL,
    size      INTEGER NOT NULL,
    sha       TEXT NOT NULL,
    last_scan TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id          TEXT PRIMARY KEY,
    area        TEXT NOT NULL,
    status      TEXT NOT NULL,
    title       TEXT NOT NULL,
    body        TEXT,
    due         TEXT,
    done        TEXT,
    note_path   TEXT,
    source_file TEXT NOT NULL,
    line_no     INTEGER NOT NULL,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    deleted_at  TEXT
);

CREATE TABLE IF NOT EXISTS task_tags (
    task_id TEXT NOT NULL,
    tag     TEXT NOT NULL,
    PRIMARY KEY (task_id, tag)
);

CREATE TABLE IF NOT EXISTS task_people (
    task_id   TEXT NOT NULL,
    person_id TEXT NOT NULL,
    PRIMARY KEY (task_id, person_id)
);

CREATE TABLE IF NOT EXISTS deps (
    task_id  TEXT NOT NULL,
    needs_id TEXT NOT NULL,
    PRIMARY KEY (task_id, needs_id)
);

CREATE TABLE IF NOT EXISTS events (
    ts          TEXT NOT NULL,
    task_id     TEXT NOT NULL,
    field       TEXT NOT NULL,
    old         TEXT,
    new         TEXT,
    source_file TEXT
);

CREATE INDEX IF NOT EXISTS events_task_ts ON events (task_id, ts);
CREATE INDEX IF NOT EXISTS events_ts ON events (ts);

-- Populated from M2 onward (meetings / people / alias resolution).

CREATE TABLE IF NOT EXISTS people (
    id           TEXT PRIMARY KEY,
    name         TEXT,
    org          TEXT,
    role         TEXT,
    relationship TEXT,
    email        TEXT,
    notes_path   TEXT
);

CREATE TABLE IF NOT EXISTS aliases (
    alias     TEXT NOT NULL,
    person_id TEXT NOT NULL,
    weight    REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (alias, person_id)
);

CREATE TABLE IF NOT EXISTS meetings (
    path  TEXT PRIMARY KEY,
    date  TEXT,
    title TEXT,
    area  TEXT              -- nullable; the meeting's area (ADR 0001). Absent area: → default_area.
);

CREATE TABLE IF NOT EXISTS meeting_people (
    path      TEXT NOT NULL,
    person_id TEXT NOT NULL,
    PRIMARY KEY (path, person_id)
);
