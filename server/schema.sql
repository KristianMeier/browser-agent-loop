-- Databasens tabeller. Køres ved opstart og kan køres igen uden skade.

-- Én række pr. gang, agenten bliver sat i gang.
CREATE TABLE IF NOT EXISTS runs (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    goal          TEXT NOT NULL,
    start_url     TEXT NOT NULL,
    mode          TEXT NOT NULL CHECK (mode IN ('demo', 'ai')),
    status        TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'done', 'fail')),
    answer        TEXT,
    evidence      TEXT,
    reason        TEXT,
    input_tokens  INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    seconds       DOUBLE PRECISION,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Kom til senere. Skrevet, så en database fra en ældre udgave bliver opdateret ved opstart.
ALTER TABLE runs ADD COLUMN IF NOT EXISTS model TEXT;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0;
ALTER TABLE runs DROP CONSTRAINT IF EXISTS runs_mode_check;
UPDATE runs SET mode = 'ai' WHERE mode = 'claude';
ALTER TABLE runs ADD CONSTRAINT runs_mode_check CHECK (mode IN ('demo', 'ai'));

-- Én række pr. skridt. run_id peger på kørslen, og skridtene slettes sammen med den.
CREATE TABLE IF NOT EXISTS steps (
    run_id        BIGINT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    number        INTEGER NOT NULL,
    url           TEXT NOT NULL,
    title         TEXT NOT NULL,
    observation   TEXT NOT NULL,   -- observe: den tekst, modellen fik
    elements      JSONB NOT NULL,  -- observe: elementernes nummer, navn og placering
    note          TEXT NOT NULL,   -- think: agentens egen note
    tool          TEXT,            -- act: værktøjet, der blev kaldt
    args          JSONB NOT NULL,  -- act: værktøjets argumenter
    result        TEXT NOT NULL,
    ok            BOOLEAN NOT NULL,
    safety_events JSONB NOT NULL DEFAULT '[]',
    verification  JSONB,
    screenshot    BYTEA,
    PRIMARY KEY (run_id, number)
);
