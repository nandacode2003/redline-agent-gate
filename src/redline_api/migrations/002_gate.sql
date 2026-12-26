-- One saved chat per content key and trial. The first one written is kept.
CREATE TABLE chats (
    key         text NOT NULL,
    trial       integer NOT NULL CHECK (trial >= 1),
    trace       jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (key, trial)
);

INSERT INTO chats (key, trial, trace)
SELECT DISTINCT ON (r.baseline_key, r.trial) r.baseline_key, r.trial, t.trace
FROM case_results r
JOIN traces t ON t.case_result_id = r.id
ORDER BY r.baseline_key, r.trial, r.id DESC;

-- Requests and tokens used per model and quota day, shared by every machine.
CREATE TABLE quota (
    model     text NOT NULL,
    day       text NOT NULL,
    requests  integer NOT NULL DEFAULT 0,
    tokens    bigint NOT NULL DEFAULT 0,
    next_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (model, day)
);

-- Judge answers, keyed by everything the judge was shown.
CREATE TABLE judge_results (
    key         text PRIMARY KEY,
    result      jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE runs ADD COLUMN report jsonb;
