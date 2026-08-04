from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "chatbot.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                session_id TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inference_logs (
                id TEXT PRIMARY KEY,
                conversation_id TEXT,
                session_id TEXT,
                provider TEXT,
                model TEXT,
                latency_ms REAL,
                prompt_tokens INTEGER,
                completion_tokens INTEGER,
                total_tokens INTEGER,
                request_status TEXT,
                input_preview TEXT,
                output_preview TEXT,
                error TEXT,
                metadata TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def create_conversation(title: Optional[str] = None, session_id: Optional[str] = None) -> Dict[str, Any]:
    conv_id = uuid.uuid4().hex
    timestamp = _now()
    safe_title = (title or f"Conversation {conv_id[:8]}").strip() or f"Conversation {conv_id[:8]}"
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO conversations (id, title, session_id, status, created_at, updated_at)
            VALUES (?, ?, ?, 'active', ?, ?)
            """,
            (conv_id, safe_title, session_id, timestamp, timestamp),
        )
        conn.commit()
    return {"id": conv_id, "title": safe_title, "session_id": session_id, "status": "active", "created_at": timestamp, "updated_at": timestamp}


def list_conversations() -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM conversations ORDER BY updated_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_conversation(conversation_id: str) -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
    return dict(row) if row else None


def get_conversation_messages(conversation_id: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    with _connect() as conn:
        if limit is None:
            rows = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conversation_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
    return [dict(row) for row in rows]


def add_message(conversation_id: str, role: str, content: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    msg_id = uuid.uuid4().hex
    timestamp = _now()
    payload = json.dumps(metadata or {}, ensure_ascii=False)
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO messages (id, conversation_id, role, content, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (msg_id, conversation_id, role, content, payload, timestamp),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (timestamp, conversation_id),
        )
        conn.commit()
    return {"id": msg_id, "conversation_id": conversation_id, "role": role, "content": content, "metadata": metadata or {}, "created_at": timestamp}


def set_conversation_status(conversation_id: str, status: str) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE conversations SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now(), conversation_id),
        )
        conn.commit()


def save_inference_log(payload: Dict[str, Any]) -> Dict[str, Any]:
    log_id = uuid.uuid4().hex
    timestamp = _now()
    row = {
        "id": log_id,
        "conversation_id": payload.get("conversation_id"),
        "session_id": payload.get("session_id"),
        "provider": payload.get("provider"),
        "model": payload.get("model"),
        "latency_ms": payload.get("latency_ms"),
        "prompt_tokens": payload.get("prompt_tokens"),
        "completion_tokens": payload.get("completion_tokens"),
        "total_tokens": payload.get("total_tokens"),
        "request_status": payload.get("request_status"),
        "input_preview": payload.get("input_preview"),
        "output_preview": payload.get("output_preview"),
        "error": payload.get("error"),
        "metadata": json.dumps(payload.get("metadata") or {}, ensure_ascii=False),
        "created_at": timestamp,
    }
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO inference_logs (
                id, conversation_id, session_id, provider, model, latency_ms,
                prompt_tokens, completion_tokens, total_tokens, request_status,
                input_preview, output_preview, error, metadata, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["id"], row["conversation_id"], row["session_id"], row["provider"], row["model"],
                row["latency_ms"], row["prompt_tokens"], row["completion_tokens"], row["total_tokens"],
                row["request_status"], row["input_preview"], row["output_preview"], row["error"],
                row["metadata"], row["created_at"],
            ),
        )
        conn.commit()
    return row


def get_inference_logs(limit: int = 20) -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM inference_logs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
