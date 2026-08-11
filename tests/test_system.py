from __future__ import annotations


def test_health_and_web_surfaces(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    for path, marker in [("/", "Two stateful AI systems"), ("/tutor", "Learner profile"), ("/research", "orchestrator")]:
        response = client.get(path)
        assert response.status_code == 200
        assert marker.lower() in response.text.lower()
