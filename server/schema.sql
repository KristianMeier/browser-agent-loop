-- Databasens tabeller. Køres ved opstart og kan køres igen uden skade.
-- SQLite har ingen typer til dato, ja/nej og JSON, så de bliver gemt som tekst og tal.

-- Én række pr. gang, agenten bliver sat i gang.
CREATE TABLE IF NOT EXISTS runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    goal          TEXT NOT NULL,
    start_url     TEXT NOT NULL,
    mode          TEXT NOT NULL CHECK (mode IN ('demo', 'ai')),
    model         TEXT,            -- kun når mode er 'ai'
    status        TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'done', 'fail')),
    answer        TEXT,
    evidence      TEXT,
    reason        TEXT,
    input_tokens  INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd      REAL NOT NULL DEFAULT 0,
    seconds       REAL,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Én række pr. skridt. run_id peger på kørslen, og skridtene slettes sammen med den.
CREATE TABLE IF NOT EXISTS steps (
    run_id        INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    number        INTEGER NOT NULL,
    url           TEXT NOT NULL,
    title         TEXT NOT NULL,
    observation   TEXT NOT NULL,   -- observe: den tekst, modellen fik
    elements      TEXT NOT NULL,   -- observe: elementernes nummer, navn og placering (JSON)
    note          TEXT NOT NULL,   -- think: agentens egen note
    tool          TEXT,            -- act: værktøjet, der blev kaldt
    args          TEXT NOT NULL,   -- act: værktøjets argumenter (JSON)
    result        TEXT NOT NULL,
    ok            INTEGER NOT NULL,  -- 1 = ja, 0 = nej
    safety_events TEXT NOT NULL DEFAULT '[]',  -- JSON
    verification  TEXT,            -- JSON
    screenshot    BLOB,
    PRIMARY KEY (run_id, number)
);
