CREATE TABLE suites (
    id          bigserial PRIMARY KEY,
    name        text NOT NULL UNIQUE,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE cases (
    id          bigserial PRIMARY KEY,
    suite_id    bigint NOT NULL REFERENCES suites (id) ON DELETE CASCADE,
    case_id     text NOT NULL,
    input_hash  text NOT NULL,
    definition  jsonb NOT NULL,
    UNIQUE (suite_id, case_id, input_hash)
);

CREATE TABLE versions (
    id           bigserial PRIMARY KEY,
    suite_id     bigint NOT NULL REFERENCES suites (id) ON DELETE CASCADE,
    prompt_hash  text NOT NULL,
    tools_hash   text NOT NULL,
    model        text NOT NULL,
    run_version  text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (suite_id, prompt_hash, tools_hash, model, run_version)
);

CREATE TABLE runs (
    id            bigserial PRIMARY KEY,
    version_id    bigint NOT NULL REFERENCES versions (id) ON DELETE CASCADE,
    kind          text NOT NULL CHECK (kind IN ('baseline', 'pr')),
    trial         integer NOT NULL CHECK (trial >= 1),
    content_hash  text NOT NULL UNIQUE,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE case_results (
    id            bigserial PRIMARY KEY,
    run_id        bigint NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    case_ref      bigint NOT NULL REFERENCES cases (id) ON DELETE CASCADE,
    baseline_key  text NOT NULL,
    trial         integer NOT NULL,
    label         text NOT NULL,
    passed        boolean NOT NULL,
    grade         jsonb NOT NULL,
    UNIQUE (run_id, case_ref)
);
CREATE INDEX case_results_key ON case_results (baseline_key, trial, id DESC);

CREATE TABLE traces (
    id              bigserial PRIMARY KEY,
    case_result_id  bigint NOT NULL UNIQUE REFERENCES case_results (id) ON DELETE CASCADE,
    trace           jsonb NOT NULL
);

CREATE TABLE blame_results (
    id          bigserial PRIMARY KEY,
    run_id      bigint NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    result      jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE judge_labels (
    id          bigserial PRIMARY KEY,
    trace_id    bigint NOT NULL REFERENCES traces (id) ON DELETE CASCADE,
    grader      text NOT NULL CHECK (grader IN ('human', 'judge')),
    verdict     jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
