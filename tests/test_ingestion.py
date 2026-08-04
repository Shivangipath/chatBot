from fastapi.testclient import TestClient

from ingestion_service.app import app


def test_ingestion_accepts_and_persists_log():
    client = TestClient(app)
    payload = {
        "conversation_id": "conv-123",
        "session_id": "session-123",
        "provider": "openai",
        "model": "gpt-4o-mini",
        "latency_ms": 135.5,
        "prompt_tokens": 10,
        "completion_tokens": 20,
        "total_tokens": 30,
        "request_status": "success",
        "input_preview": "hello",
        "output_preview": "hi there",
        "error": None,
        "metadata": {"region": "us-east-1"},
    }

    response = client.post("/logs", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "accepted"
    assert data["conversation_id"] == "conv-123"
    assert data["total_tokens"] == 30


def test_ingestion_rejects_invalid_payload():
    client = TestClient(app)
    response = client.post("/logs", json={"provider": "openai"})
    assert response.status_code == 422
