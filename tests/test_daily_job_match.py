from uuid import uuid4

from conftest import SYNTHETIC_RESUME_LINES


SETTINGS = {"model": "synthetic-embedding", "dimensions": 4, "max_input_chars": 2000}


def test_resume_embedding_uses_redacted_text_without_generating_terms(client, auth, fake_llm):
    correlation = str(uuid4())
    response = client.post("/daily-job-match/resume", headers=auth, json={
        **SETTINGS, "correlation_id": correlation, "s3_key": "resumes/ok.pdf",
    })

    assert response.status_code == 200
    assert response.json()["correlation_id"] == correlation
    assert len(response.json()["embedding"]) == SETTINGS["dimensions"]
    assert fake_llm.embedding_models == [SETTINGS["model"]]
    assert SYNTHETIC_RESUME_LINES[0] not in fake_llm.embedding_inputs[0]
    assert fake_llm.calls == []


def test_job_embeddings_require_auth_and_preserve_input_order(client, auth, fake_llm):
    payload = {**SETTINGS, "correlation_id": str(uuid4()), "descriptions": ["Build APIs", "Analyze data"]}
    assert client.post("/daily-job-match/embeddings", json=payload).status_code == 401
    response = client.post("/daily-job-match/embeddings", headers=auth, json=payload)
    assert response.status_code == 200
    assert response.json()["model"] == SETTINGS["model"]
    assert len(response.json()["embeddings"]) == 2
    assert fake_llm.embedding_models == [SETTINGS["model"]]
    assert fake_llm.embedding_inputs == payload["descriptions"]


def test_job_embedding_validates_configured_limits(client, auth, fake_llm):
    payload = {**SETTINGS, "correlation_id": str(uuid4()), "descriptions": ["Build APIs"]}
    assert client.post("/daily-job-match/embeddings", headers=auth,
                       json={**payload, "max_input_chars": 3}).status_code == 422
    assert fake_llm.embedding_inputs == []

    response = client.post("/daily-job-match/embeddings", headers=auth,
                           json={**payload, "dimensions": 5})
    assert response.status_code == 502
    assert response.json()["error_code"] == "INVALID_AI_RESPONSE"
