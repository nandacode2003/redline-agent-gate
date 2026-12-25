from fastapi.testclient import TestClient

from redline_api.main import create_app

KEY = "a" * 64


class Memory:
    def __init__(self):
        self.runs = []

    def save_run(self, run):
        self.runs.append(run)
        return {"run_id": len(self.runs), "stored": len(run["results"])}

    def baseline(self, key):
        return [
            {"trial": run["trial"], "label": r["label"], "trace": r["trace"]}
            for run in self.runs
            for r in run["results"]
            if r["baseline_key"] == key
        ]


PAYLOAD = {
    "suite": "fake",
    "kind": "baseline",
    "trial": 1,
    "version": {"prompt_hash": "p", "tools_hash": "t", "model": "m", "run_version": "1"},
    "results": [
        {
            "case_id": "case-1",
            "baseline_key": KEY,
            "case_input_hash": "h",
            "definition": {"id": "case-1"},
            "label": "PASSED ONCE",
            "grade": {"passed": True},
            "trace": {"events": []},
        }
    ],
}


def client():
    return TestClient(create_app(Memory(), "secret-token"))


def test_health():
    assert client().get("/health").json() == {"status": "ok"}


def test_ingest_needs_the_token():
    api = client()
    assert api.post("/v1/runs", json=PAYLOAD).status_code == 401
    wrong = {"Authorization": "Bearer nope"}
    assert api.post("/v1/runs", json=PAYLOAD, headers=wrong).status_code == 401


def test_an_empty_token_never_authorises():
    api = TestClient(create_app(Memory(), ""))
    assert api.post("/v1/runs", json=PAYLOAD, headers={"Authorization": "Bearer "}).status_code == 401


def test_saved_baseline_reads_back():
    api = client()
    assert api.get(f"/v1/baselines/{KEY}").status_code == 404
    sent = api.post("/v1/runs", json=PAYLOAD, headers={"Authorization": "Bearer secret-token"})
    assert sent.status_code == 201
    runs = api.get(f"/v1/baselines/{KEY}").json()["runs"]
    assert runs == [{"trial": 1, "label": "PASSED ONCE", "trace": {"events": []}}]
