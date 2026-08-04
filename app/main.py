from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.db import add_message, create_conversation, get_conversation, get_conversation_messages, get_inference_logs, init_db, list_conversations, set_conversation_status
from app.logging_sdk import InferenceLogger
from app.providers import generate_with_provider

app = FastAPI(title="LLM Chatbot")
init_db()

logger = InferenceLogger()


class ConversationCreateRequest(BaseModel):
    title: Optional[str] = None


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str = Field(..., min_length=1)
    session_id: Optional[str] = None


DASHBOARD_PAGE = """
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>LLM Dashboard</title>
    <style>
      body { font-family: Arial, sans-serif; background: #eef3f9; margin: 0; padding: 30px; }
      .container { max-width: 1100px; margin: 0 auto; }
      .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 18px; margin-top: 20px; }
      .card { background: white; border-radius: 12px; padding: 18px; box-shadow: 0 4px 12px rgba(0,0,0,0.06); }
      h1 { margin: 0 0 20px; }
      .kpi { font-size: 28px; font-weight: 700; }
      .muted { color: #6c7890; }
      table { width: 100%; border-collapse: collapse; margin-top: 24px; }
      th, td { padding: 12px; border-bottom: 1px solid #e6ebf3; text-align: left; }
      .bar { background: #eaf1ff; border-radius: 999px; overflow: hidden; }
      .bar > span { display: block; height: 12px; background: linear-gradient(90deg, #1f6feb, #4f8ef7); border-radius: 999px; }
    </style>
  </head>
  <body>
    <div class="container">
      <h1>LLM Dashboard</h1>
      <div class="grid">
        <div class="card"><div class="muted">Total Requests</div><div id="totalRequests" class="kpi">0</div></div>
        <div class="card"><div class="muted">Error Rate</div><div id="errorRate" class="kpi">0%</div></div>
        <div class="card"><div class="muted">Avg Latency</div><div id="avgLatency" class="kpi">0 ms</div></div>
      </div>
      <table>
        <thead><tr><th>Provider</th><th>Count</th><th>Share</th></tr></thead>
        <tbody id="providerTable"></tbody>
      </table>
    </div>

    <script>
      async function loadMetrics() {
        const res = await fetch('/api/metrics');
        const data = await res.json();
        document.getElementById('totalRequests').textContent = data.total_requests || 0;
        document.getElementById('errorRate').textContent = ((data.error_rate || 0) * 100).toFixed(1) + '%';
        document.getElementById('avgLatency').textContent = (data.avg_latency_ms || 0) + ' ms';
        const rows = Object.entries(data.providers || {});
        const total = rows.reduce((sum, [, count]) => sum + Number(count), 0) || 1;
        const body = document.getElementById('providerTable');
        body.innerHTML = rows.map(([provider, count]) => {
          const pct = ((Number(count) / total) * 100).toFixed(1);
          return `<tr><td>${provider}</td><td>${count}</td><td><div class="bar"><span style="width:${pct}%"></span></div></td></tr>`;
        }).join('');
      }
      loadMetrics();
    </script>
  </body>
</html>
"""

HTML_PAGE = """
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>LLM Chatbot</title>
    <style>
      body { font-family: Arial, sans-serif; background: #f4f6fb; margin: 0; padding: 20px; }
      .container { max-width: 1000px; margin: 0 auto; }
      .layout { display: grid; grid-template-columns: 260px 1fr; gap: 20px; }
      .panel { background: white; border-radius: 12px; box-shadow: 0 2px 12px rgba(0,0,0,0.08); padding: 18px; }
      .conversation-list { list-style: none; padding: 0; margin: 12px 0 0 0; }
      .conversation-item { display: flex; justify-content: space-between; align-items: center; padding: 10px 8px; border-radius: 8px; cursor: pointer; }
      .conversation-item:hover { background: #eef3ff; }
      .conversation-item.active { background: #e7f0ff; }
      .chat-box { min-height: 300px; max-height: 480px; overflow-y: auto; padding: 12px; border: 1px solid #dfe6f4; border-radius: 8px; background: #fafbff; }
      .message { margin: 10px 0; padding: 10px 12px; border-radius: 10px; max-width: 80%; }
      .user { margin-left: auto; background: #1f6feb; color: white; }
      .assistant { background: #e8edf7; color: #182033; }
      input, button, textarea { font: inherit; }
      .controls { display: flex; gap: 10px; margin-top: 12px; }
      textarea { flex: 1; min-height: 48px; resize: vertical; }
      button { background: #1f6feb; color: white; border: none; border-radius: 8px; padding: 10px 14px; cursor: pointer; }
      .alt { background: #edf2ff; color: #203153; }
      .muted { color: #6a758d; font-size: 12px; }
    </style>
  </head>
  <body>
    <div class="container">
      <h1>LLM Chatbot</h1>
      <div class="layout">
        <aside class="panel">
          <h3>Conversations</h3>
          <button id="newConversationBtn" class="alt">New Chat</button>
          <ul id="conversationList" class="conversation-list"></ul>
        </aside>
        <main class="panel">
          <div id="conversationHeader" class="muted">Select a conversation</div>
          <div id="chatBox" class="chat-box"></div>
          <div class="controls">
            <textarea id="messageInput" placeholder="Type your message..."></textarea>
            <button id="sendBtn">Send</button>
          </div>
          <div class="controls" style="margin-top:10px;">
            <button id="cancelBtn" class="alt">Cancel</button>
            <button id="resumeBtn" class="alt">Resume</button>
          </div>
        </main>
      </div>
    </div>

    <script>
      const state = {
        conversations: [],
        activeConversationId: null,
      };

      async function api(path, options = {}) {
        const response = await fetch(path, {
          headers: { 'Content-Type': 'application/json' },
          ...options,
        });
        if (!response.ok) {
          throw new Error(`Request failed: ${response.status}`);
        }
        return response.json();
      }

      function renderConversationList() {
        const list = document.getElementById('conversationList');
        list.innerHTML = '';
        state.conversations.forEach((conv) => {
          const item = document.createElement('li');
          item.className = 'conversation-item ' + (conv.id === state.activeConversationId ? 'active' : '');
          item.innerHTML = `<span>${conv.title}</span><span class="muted">${conv.status}</span>`;
          item.addEventListener('click', () => {
            state.activeConversationId = conv.id;
            loadConversationMessages(conv.id);
            renderConversationList();
          });
          list.appendChild(item);
        });
      }

      async function loadConversations() {
        const data = await api('/api/conversations');
        state.conversations = data;
        if (!state.activeConversationId && data.length) {
          state.activeConversationId = data[0].id;
        }
        renderConversationList();
        if (state.activeConversationId) {
          loadConversationMessages(state.activeConversationId);
        }
      }

      async function loadConversationMessages(conversationId) {
        const messages = await api(`/api/conversations/${conversationId}/messages`);
        const chatBox = document.getElementById('chatBox');
        const header = document.getElementById('conversationHeader');
        header.textContent = 'Conversation: ' + (state.conversations.find(c => c.id === conversationId)?.title || 'Chat');
        chatBox.innerHTML = '';
        messages.forEach((msg) => {
          const row = document.createElement('div');
          row.className = 'message ' + (msg.role === 'user' ? 'user' : 'assistant');
          row.textContent = msg.content;
          chatBox.appendChild(row);
        });
        chatBox.scrollTop = chatBox.scrollHeight;
      }

      async function createConversation(title = 'New Chat') {
        const data = await api('/api/conversations', {
          method: 'POST',
          body: JSON.stringify({ title }),
        });
        state.activeConversationId = data.conversation_id;
        await loadConversations();
      }

      async function sendMessage() {
        const input = document.getElementById('messageInput');
        const message = input.value.trim();
        if (!message || !state.activeConversationId) return;
        input.value = '';
        await api('/api/chat', {
          method: 'POST',
          body: JSON.stringify({ conversation_id: state.activeConversationId, message, session_id: 'ui-session' }),
        });
        await loadConversationMessages(state.activeConversationId);
        await loadConversations();
      }

      async function cancelConversation() {
        if (!state.activeConversationId) return;
        await api(`/api/conversations/${state.activeConversationId}/cancel`, { method: 'POST' });
        await loadConversations();
      }

      async function resumeConversation() {
        if (!state.activeConversationId) return;
        await api(`/api/conversations/${state.activeConversationId}/resume`, { method: 'POST' });
        await loadConversations();
      }

      document.getElementById('newConversationBtn').addEventListener('click', () => createConversation());
      document.getElementById('sendBtn').addEventListener('click', sendMessage);
      document.getElementById('cancelBtn').addEventListener('click', cancelConversation);
      document.getElementById('resumeBtn').addEventListener('click', resumeConversation);
      document.getElementById('messageInput').addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && !event.shiftKey) {
          event.preventDefault();
          sendMessage();
        }
      });

      loadConversations();
    </script>
  </body>
</html>
"""


def _build_provider_response(message: str, history: List[Dict[str, Any]]) -> Tuple[str, str, Optional[int], Optional[int], Optional[int], Dict[str, Any]]:
    provider_name = os.getenv("MODEL_PROVIDER", "openai")
    model_name = os.getenv("MODEL_NAME", "gpt-4o-mini")
    return generate_with_provider(message, history, provider_name=provider_name, model_name=model_name)


@app.get("/", response_class=HTMLResponse)
def root() -> HTMLResponse:
    return HTMLResponse(content=HTML_PAGE)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    return HTMLResponse(content=DASHBOARD_PAGE)


@app.post("/api/conversations")
def create_conversation_endpoint(payload: ConversationCreateRequest):
    conv = create_conversation(title=payload.title, session_id="default-session")
    return {"conversation_id": conv["id"], "title": conv["title"], "status": conv["status"]}


@app.get("/api/conversations")
def list_conversations_endpoint():
    return list_conversations()


@app.get("/api/conversations/{conversation_id}/messages")
def read_messages(conversation_id: str):
    conversation = get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return get_conversation_messages(conversation_id)


@app.post("/api/conversations/{conversation_id}/cancel")
def cancel_conversation(conversation_id: str):
    conversation = get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    set_conversation_status(conversation_id, "cancelled")
    return {"conversation_id": conversation_id, "status": "cancelled"}


@app.post("/api/conversations/{conversation_id}/resume")
def resume_conversation(conversation_id: str):
    conversation = get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    set_conversation_status(conversation_id, "active")
    return {"conversation_id": conversation_id, "status": "active"}


@app.post("/api/chat")
def chat(payload: ChatRequest):
    conversation = None
    if payload.conversation_id:
        conversation = get_conversation(payload.conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conversation = create_conversation(title="New Chat", session_id=payload.session_id or "default-session")

    conversation_id = conversation["id"]
    add_message(conversation_id, "user", payload.message)
    history = get_conversation_messages(conversation_id)
    start = time.perf_counter()
    response_text, provider, prompt_tokens, completion_tokens, total_tokens, metadata = _build_provider_response(payload.message, history)
    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    request_status = "success"
    error = None
    if metadata.get("error"):
        request_status = "error"
        error = metadata["error"]
    add_message(conversation_id, "assistant", response_text)
    log_payload = logger.build_payload(
        conversation_id=conversation_id,
        session_id=payload.session_id or conversation["session_id"] or "default-session",
        provider=provider,
        model=os.getenv("MODEL_NAME", "gpt-4o-mini"),
        latency_ms=latency_ms,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        request_status=request_status,
        input_preview=payload.message[:200],
        output_preview=response_text[:200],
        error=error,
        metadata=metadata,
    )
    logger.log(**log_payload)
    return {
        "conversation_id": conversation_id,
        "response": response_text,
        "status": request_status,
        "session_id": payload.session_id or conversation["session_id"] or "default-session",
    }


@app.get("/api/metrics")
def metrics_summary():
    logs = get_inference_logs(limit=200)
    total_requests = len(logs)
    providers = {}
    success = 0
    for item in logs:
        provider_name = item.get("provider") or "unknown"
        providers[provider_name] = providers.get(provider_name, 0) + 1
        if item.get("request_status") == "success":
            success += 1
    error_rate = 0.0
    if total_requests:
        error_rate = round((total_requests - success) / total_requests, 4)
    return {
        "total_requests": total_requests,
        "providers": providers,
        "success_count": success,
        "error_rate": error_rate,
        "avg_latency_ms": round(sum(float(item.get("latency_ms") or 0) for item in logs) / max(total_requests, 1), 2),
    }


@app.get("/api/chat/stream")
def chat_stream(conversation_id: Optional[str] = None, message: Optional[str] = None, session_id: Optional[str] = None):
    if not message:
        raise HTTPException(status_code=400, detail="message is required")

    if conversation_id:
        conversation = get_conversation(conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conversation = create_conversation(title="Stream Chat", session_id=session_id or "default-session")
        conversation_id = conversation["id"]

    add_message(conversation_id, "user", message)
    history = get_conversation_messages(conversation_id)

    def stream_response():
        response_text, provider, prompt_tokens, completion_tokens, total_tokens, metadata = _build_provider_response(message, history)
        chunks = [response_text[i:i+18] for i in range(0, len(response_text), 18)]
        for idx, chunk in enumerate(chunks):
            yield f"data: {chunk}\n\n"
            time.sleep(0.05)
        yield "event: done\ndata: complete\n\n"

        add_message(conversation_id, "assistant", response_text)
        log_payload = logger.build_payload(
            conversation_id=conversation_id,
            session_id=session_id or conversation["session_id"] or "default-session",
            provider=provider,
            model=os.getenv("MODEL_NAME", "gpt-4o-mini"),
            latency_ms=0.0,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            request_status="success",
            input_preview=message[:200],
            output_preview=response_text[:200],
            metadata=metadata,
        )
        logger.log(**log_payload)

    return StreamingResponse(stream_response(), media_type="text/event-stream")
