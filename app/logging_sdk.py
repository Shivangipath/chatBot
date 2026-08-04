from __future__ import annotations

import os
import re
from typing import Any, Dict, Optional

import httpx


class InferenceLogger:
    def __init__(self, ingestion_url: Optional[str] = None) -> None:
        self.ingestion_url = ingestion_url or os.getenv("INGESTION_URL", "http://localhost:8001/logs")

    @staticmethod
    def redact_text(value: Optional[str]) -> str:
        if not value:
            return ""
        text = value
        text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[EMAIL]", text)
        text = re.sub(r"\+?\d[\d\s\-()]{7,}\d", "[PHONE]", text)
        text = re.sub(r"\b(?:sk|api[_-]?key|token|secret)[A-Za-z0-9_\-: ]{4,}\b", "[REDACTED]", text, flags=re.IGNORECASE)
        return text

    def build_payload(
        self,
        *,
        conversation_id: Optional[str],
        session_id: Optional[str],
        provider: str,
        model: str,
        latency_ms: Optional[float],
        prompt_tokens: Optional[int],
        completion_tokens: Optional[int],
        total_tokens: Optional[int],
        request_status: str,
        input_preview: Optional[str] = None,
        output_preview: Optional[str] = None,
        error: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "conversation_id": conversation_id,
            "session_id": session_id,
            "provider": provider,
            "model": model,
            "latency_ms": latency_ms,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "request_status": request_status,
            "input_preview": self.redact_text(input_preview),
            "output_preview": self.redact_text(output_preview),
            "error": self.redact_text(error),
            "metadata": metadata or {},
        }

    def log(self, **kwargs: Any) -> Dict[str, Any]:
        payload = self.build_payload(**kwargs)
        try:
            response = httpx.post(self.ingestion_url, json=payload, timeout=5.0)
            response.raise_for_status()
            return {"status": "accepted", "payload": payload, "http_status": response.status_code}
        except Exception:
            return {"status": "deferred", "payload": payload, "error": "ingestion_unavailable"}
