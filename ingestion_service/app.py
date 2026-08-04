from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.db import init_db, save_inference_log

app = FastAPI(title="Inference Ingestion Service")
init_db()


class LogPayload(BaseModel):
    conversation_id: Optional[str] = None
    session_id: Optional[str] = None
    provider: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    latency_ms: Optional[float] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    request_status: str = Field(default="success")
    input_preview: Optional[str] = None
    output_preview: Optional[str] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("request_status")
    @classmethod
    def status_must_be_valid(cls, value: str) -> str:
        allowed = {"success", "error", "pending", "cancelled"}
        if value not in allowed:
            raise ValueError(f"request_status must be one of {sorted(allowed)}")
        return value


@app.post("/logs")
def ingest_log(payload: LogPayload):
    record = save_inference_log(payload.model_dump())
    return {
        "status": "accepted",
        "record_id": record["id"],
        "conversation_id": payload.conversation_id,
        "total_tokens": payload.total_tokens,
    }


@app.get("/health")
def health():
    return {"status": "ok"}
