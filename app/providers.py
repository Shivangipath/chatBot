from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

try:
    from openai import OpenAI
except Exception:  # pragma: no cover - optional dependency is installed for this repo
    OpenAI = None


class BaseProvider:
    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or os.getenv("MODEL_NAME", "gpt-4o-mini")

    def generate(self, message: str, history: List[Dict[str, Any]]) -> Tuple[str, Optional[int], Optional[int], Optional[int], Dict[str, Any]]:
        raise NotImplementedError


class LocalProvider(BaseProvider):
    name = "local"

    def generate(self, message: str, history: List[Dict[str, Any]]) -> Tuple[str, Optional[int], Optional[int], Optional[int], Dict[str, Any]]:
        fallback = "Thanks for the message. I’m running in local fallback mode so the demo works without external API credentials."
        if "5-word" in message.lower() or "five word" in message.lower():
            fallback = "hello world from chatbot"
        elif "hello" in message.lower() or "hi" in message.lower():
            fallback = "Hello! I’m here to help you with your chat."
        elif history:
            last_user = next((item["content"] for item in reversed(history) if item["role"] == "user"), message)
            fallback = f"You said: {last_user}. I can continue this conversation with short context memory in the demo app."
        prompt_tokens = len(message.split())
        completion_tokens = len(fallback.split())
        total_tokens = prompt_tokens + completion_tokens
        return fallback, prompt_tokens, completion_tokens, total_tokens, {"provider": self.name, "model": self.model_name, "source": "fallback"}


class OpenAIProvider(BaseProvider):
    name = "openai"

    def generate(self, message: str, history: List[Dict[str, Any]]) -> Tuple[str, Optional[int], Optional[int], Optional[int], Dict[str, Any]]:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY is not configured")
        if OpenAI is None:
            raise ImportError("openai package is not available")

        client = OpenAI(api_key=api_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
        context = [{"role": "system", "content": "You are a helpful chatbot. Brief and clear."}]
        for item in history[-6:]:
            context.append({"role": item["role"], "content": item["content"]})
        context.append({"role": "user", "content": message})

        completion = client.chat.completions.create(
            model=self.model_name or "gpt-4o-mini",
            messages=context,
            temperature=0.2,
        )
        reply = completion.choices[0].message.content or "I did not receive a response."
        usage = getattr(completion, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", None)
        completion_tokens = getattr(usage, "completion_tokens", None)
        total_tokens = getattr(usage, "total_tokens", None)
        return reply.strip(), prompt_tokens, completion_tokens, total_tokens, {"provider": self.name, "model": self.model_name, "source": "openai"}


class ProviderFactory:
    @staticmethod
    def build(provider_name: Optional[str] = None, model_name: Optional[str] = None) -> BaseProvider:
        name = (provider_name or os.getenv("MODEL_PROVIDER", "openai") or "local").lower()
        model = model_name or os.getenv("MODEL_NAME", "gpt-4o-mini")
        if name == "openai":
            return OpenAIProvider(model)
        return LocalProvider(model)


def generate_with_provider(message: str, history: List[Dict[str, Any]], provider_name: Optional[str] = None, model_name: Optional[str] = None) -> Tuple[str, str, Optional[int], Optional[int], Optional[int], Dict[str, Any]]:
    provider = ProviderFactory.build(provider_name=provider_name, model_name=model_name)
    try:
        response_text, prompt_tokens, completion_tokens, total_tokens, metadata = provider.generate(message, history)
        return response_text, provider.name, prompt_tokens, completion_tokens, total_tokens, metadata
    except Exception as exc:  # pragma: no cover - fallback is expected for local demo
        fallback_provider = LocalProvider(model_name or os.getenv("MODEL_NAME", "gpt-4o-mini"))
        fallback_text, prompt_tokens, completion_tokens, total_tokens, fallback_meta = fallback_provider.generate(message, history)
        metadata = {"provider": provider.name, "model": fallback_provider.model_name, "error": str(exc), "source": "fallback_after_error"}
        return fallback_text, provider.name, prompt_tokens, completion_tokens, total_tokens, metadata
