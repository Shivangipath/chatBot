from app.logging_sdk import InferenceLogger


def test_logger_builds_payload():
    logger = InferenceLogger(ingestion_url="http://example.com/logs")
    payload = logger.build_payload(
        conversation_id="conv-1",
        session_id="session-1",
        provider="openai",
        model="gpt-4o-mini",
        latency_ms=123.0,
        prompt_tokens=12,
        completion_tokens=10,
        total_tokens=22,
        request_status="success",
        input_preview="hello",
        output_preview="world",
        metadata={"region": "us"},
    )

    assert payload["conversation_id"] == "conv-1"
    assert payload["provider"] == "openai"
    assert payload["total_tokens"] == 22
    assert payload["metadata"]["region"] == "us"
