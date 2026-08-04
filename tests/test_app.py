from fastapi.testclient import TestClient

from app.main import app


def test_root_serves_frontend():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "chatbot" in response.text.lower()


def test_create_conversation_and_fetch_list():
    client = TestClient(app)
    response = client.post("/api/conversations", json={"title": "My Test Chat"})
    assert response.status_code == 200
    data = response.json()
    assert "conversation_id" in data

    list_response = client.get("/api/conversations")
    assert list_response.status_code == 200
    conversations = list_response.json()
    assert any(conv["id"] == data["conversation_id"] for conv in conversations)


def test_chat_endpoint_accepts_message_and_returns_answer():
    client = TestClient(app)
    conversation = client.post("/api/conversations", json={"title": "Demo"}).json()
    response = client.post(
        "/api/chat",
        json={
            "conversation_id": conversation["conversation_id"],
            "message": "Write a 5-word answer: hello world",
            "session_id": "session-test",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert "response" in body
    assert body["response"]


def test_metrics_endpoint_returns_basic_summary():
    client = TestClient(app)
    response = client.get("/api/metrics")
    assert response.status_code == 200
    data = response.json()
    assert "total_requests" in data
    assert "providers" in data
    assert "error_rate" in data


def test_logger_redacts_pii():
    from app.logging_sdk import InferenceLogger

    redacted = InferenceLogger.redact_text("Contact me at shivangi@example.com or +1-555-123-4567")
    assert "example.com" not in redacted
    assert "555" not in redacted
    assert "[EMAIL]" in redacted or "[PHONE]" in redacted


def test_streaming_chat_endpoint_returns_chunks():
    client = TestClient(app)
    conversation = client.post("/api/conversations", json={"title": "Stream Demo"}).json()
    response = client.get(
        "/api/chat/stream",
        params={
            "conversation_id": conversation["conversation_id"],
            "message": "write a 3-word answer",
            "session_id": "stream-session",
        },
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers.get("content-type", "")
    assert "data:" in response.text.lower()


def test_dashboard_page_serves_metrics_ui():
    client = TestClient(app)
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "dashboard" in response.text.lower()
