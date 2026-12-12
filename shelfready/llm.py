"""Optional language-model layer.

ShelfReady never needs a model to decide what is legal: the verifier is
deterministic and runs offline. A model is useful for two jobs around the edges —
reading a messy supplier specification sheet into a formulation, and writing the
compliance memo in plain language. Both are optional, both fall back to a
deterministic path, and neither can change a verdict.

Supported with environment variables only (no SDKs, no dependencies):

* openai   OPENAI_API_KEY, optional OPENAI_MODEL, OPENAI_BASE_URL
* groq     GROQ_API_KEY, optional GROQ_MODEL (OpenAI-compatible)
* ollama   no key, OLLAMA_MODEL (default llama3.1), OLLAMA_HOST
* anthropic ANTHROPIC_API_KEY, optional ANTHROPIC_MODEL
* google   GOOGLE_API_KEY or GEMINI_API_KEY, optional GEMINI_MODEL
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "groq": "llama-3.3-70b-versatile",
    "ollama": "llama3.1",
    "anthropic": "claude-sonnet-4-5",
    "google": "gemini-2.5-flash",
}

KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "ollama": None,
    "anthropic": "ANTHROPIC_API_KEY",
    "google": "GOOGLE_API_KEY",
}


class LLMError(RuntimeError):
    pass


def provider_status() -> list[dict[str, Any]]:
    rows = []
    for name in DEFAULT_MODELS:
        key_env = KEY_ENV[name]
        key = os.environ.get(key_env) if key_env else None
        available = True if key_env is None else bool(key or (name == "google" and os.environ.get("GEMINI_API_KEY")))
        rows.append(
            {
                "provider": name,
                "available": available,
                "key_env": key_env,
                "model": os.environ.get(f"{name.upper()}_MODEL", DEFAULT_MODELS[name]),
            }
        )
    return rows


def select_provider(provider: str | None = None) -> tuple[str, str, str]:
    """Return (provider, model, api_key) for the first usable provider."""
    order = [provider] if provider and provider != "auto" else ["openai", "anthropic", "google", "groq", "ollama"]
    for name in order:
        if name not in DEFAULT_MODELS:
            raise LLMError(f"Unknown provider {name!r}. Choose from {', '.join(DEFAULT_MODELS)}.")
        key_env = KEY_ENV.get(name)
        key = os.environ.get(key_env, "") if key_env else ""
        if name == "google":
            key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY", "")
        if name == "ollama":
            return name, os.environ.get("OLLAMA_MODEL", DEFAULT_MODELS[name]), ""
        if key:
            return name, os.environ.get(f"{name.upper()}_MODEL", DEFAULT_MODELS[name]), key
    raise LLMError(
        "No model provider configured. Set OPENAI_API_KEY, ANTHROPIC_API_KEY, GOOGLE_API_KEY or GROQ_API_KEY, "
        "or run Ollama locally. ShelfReady works without a model: use the deterministic planner."
    )


def _post(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:600]
        raise LLMError(f"{url} returned HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError(f"Could not reach {url}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise LLMError(f"{url} returned non-JSON: {exc}") from exc


def chat(
    messages: list[dict[str, str]],
    *,
    provider: str | None = None,
    model: str | None = None,
    json_mode: bool = False,
    temperature: float = 0.2,
    timeout: float = 60.0,
) -> str:
    name, default_model, key = select_provider(provider)
    model = model or default_model
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system").strip()
    turns = [m for m in messages if m["role"] != "system"]

    if name in ("openai", "groq", "ollama"):
        base = {
            "openai": os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            "groq": "https://api.groq.com/openai/v1",
            "ollama": os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/v1",
        }[name]
        payload: dict[str, Any] = {
            "model": model,
            "messages": ([{"role": "system", "content": system}] if system else []) + turns,
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"content-type": "application/json"}
        if key:
            headers["authorization"] = f"Bearer {key}"
        data = _post(f"{base}/chat/completions", payload, headers, timeout)
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as exc:
            raise LLMError(f"Unexpected response shape from {name}: {str(data)[:400]}") from exc

    if name == "anthropic":
        payload = {
            "model": model,
            "max_tokens": 1400,
            "temperature": temperature,
            "system": system or None,
            "messages": turns,
        }
        headers = {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
        data = _post("https://api.anthropic.com/v1/messages", payload, headers, timeout)
        try:
            return "".join(block.get("text", "") for block in data["content"] if block.get("type") == "text")
        except (KeyError, TypeError) as exc:
            raise LLMError(f"Unexpected response shape from anthropic: {str(data)[:400]}") from exc

    if name == "google":
        text = "\n\n".join(([system] if system else []) + [m["content"] for m in turns])
        payload = {"contents": [{"role": "user", "parts": [{"text": text}]}], "generationConfig": {"temperature": temperature}}
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        data = _post(url, payload, {"content-type": "application/json"}, timeout)
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise LLMError(f"Unexpected response shape from google: {str(data)[:400]}") from exc

    raise LLMError(f"Provider {name} is not implemented.")


def extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("The model did not return a JSON object.")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError(f"The model returned invalid JSON: {exc}") from exc
