from __future__ import annotations


def test_tutor_builds_and_updates_compact_learner_state(client):
    first = client.post(
        "/api/tutor/chat",
        json={"message": "I'm confused about how ARP and the default gateway work together.", "mode": "step-by-step"},
    )
    assert first.status_code == 200
    payload = first.json()
    assert payload["grounded"] is True
    assert set(payload["focus_concepts"]) == {"arp", "default gateway"}
    assert set(payload["learner_state"]["confused_about"]) == {"arp", "default gateway"}
    assert "Step 1" in payload["answer"]

    second = client.post(
        "/api/tutor/chat",
        json={
            "session_id": payload["session_id"],
            "message": "I understand ARP now—it makes sense.",
            "mode": "concise",
        },
    )
    assert second.status_code == 200
    updated = second.json()["learner_state"]
    assert "arp" in updated["understands"]
    assert "arp" not in updated["confused_about"]
    assert updated["preferred_explanation"] == "concise"


def test_tutor_guardrail_limits_unsupported_local_answers(client):
    response = client.post(
        "/api/tutor/chat",
        json={"message": "Explain medieval textile tax policy", "mode": "beginner"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["grounded"] is False
    assert payload["guardrail_note"]
    assert payload["confidence"] < 0.5


def test_quiz_and_feedback_complete_learning_loop(client):
    chat = client.post(
        "/api/tutor/chat",
        json={"message": "I'm confused about ARP", "mode": "example-driven"},
    ).json()
    quiz = client.post("/api/tutor/quiz", json={"session_id": chat["session_id"]})
    assert quiz.status_code == 200
    assert quiz.json()["concept"] == "arp"
    feedback = client.post(
        f"/api/tutor/sessions/{chat['session_id']}/feedback",
        json={"helpful": True, "score": 1},
    )
    assert feedback.status_code == 200
    assert feedback.json()["learner_state"]["mastery_score"] > chat["learner_state"]["mastery_score"]

