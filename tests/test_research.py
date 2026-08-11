from __future__ import annotations


def test_demo_research_pipeline_returns_cited_evidence_and_trace(client):
    session = client.post("/api/research/demo")
    assert session.status_code == 200
    session_data = session.json()
    assert len(session_data["documents"]) == 3

    response = client.post(
        "/api/research/ask",
        json={
            "session_id": session_data["session_id"],
            "query": "Compare the methodology, datasets, results, and limitations across these papers.",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["supported"] is True
    assert len(payload["plan"]) == 4
    assert len(payload["trace"]) == 4
    assert payload["evidence"]
    assert all(item["citation"].startswith("[") for item in payload["evidence"])
    assert any(item["citation"] in payload["answer"] for item in payload["evidence"])


def test_text_upload_is_chunked_and_searchable(client):
    session_id = client.post("/api/research/sessions").json()["session_id"]
    text = (
        "Orbital Study\n\nMethodology: We observed 80 simulations of satellite motion. "
        "Results: prediction error fell by 24 percent. Limitations: the study used synthetic data only."
    )
    upload = client.post(
        "/api/research/upload",
        data={"session_id": session_id},
        files={"files": ("orbital.md", text, "text/markdown")},
    )
    assert upload.status_code == 200
    assert upload.json()["session"]["documents"][0]["chunks"] >= 1

    answer = client.post(
        "/api/research/ask",
        json={"session_id": session_id, "query": "What limitation did the orbital study report?"},
    )
    assert answer.status_code == 200
    assert answer.json()["supported"] is True
    assert "orbital.md" in answer.json()["answer"]


def test_research_guardrail_blocks_unrelated_question(client):
    session_id = client.post("/api/research/demo").json()["session_id"]
    response = client.post(
        "/api/research/ask",
        json={"session_id": session_id, "query": "What is the recipe for sourdough bread?"},
    )
    assert response.status_code == 200
    assert response.json()["supported"] is False

