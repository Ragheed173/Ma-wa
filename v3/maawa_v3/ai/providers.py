"""LLM provider adapters (Gemini free tier primary, Groq free tier fallback).

NOTE: request/response shapes follow each provider's documented JSON APIs as I know them, but have NOT been verified
against the live services from this environment (network blocked). Model names are never guessed: set GEMINI_MODEL /
GROQ_MODEL. Keys are sent only in headers and never logged.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request


class ProviderError(RuntimeError):
    pass


def default_transport(url: str, headers: dict, body: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read(2_000_000))
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"HTTP {exc.code}") from None  # never echo response bodies or headers
    except (urllib.error.URLError, ValueError, TimeoutError) as exc:
        raise ProviderError(f"request failed: {type(exc).__name__}") from None


def _parse_json_text(text) -> dict:
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        raise ProviderError("provider did not return JSON") from None
    if not isinstance(data, dict):
        raise ProviderError("provider JSON is not an object")
    return data


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str | None, transport=default_transport, timeout: float = 60.0):
        if not model:
            raise ProviderError("Gemini model must be configured (GEMINI_MODEL); it is not guessed")
        self.api_key, self.model, self.transport, self.timeout = api_key, model, transport, timeout

    def complete(self, system: str, user: str) -> dict:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
        payload = self.transport(url, {"x-goog-api-key": self.api_key}, body, self.timeout)
        try:
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("unexpected Gemini response shape") from None
        return _parse_json_text(text)


class GroqProvider:
    name = "groq"

    def __init__(self, api_key: str, model: str | None, transport=default_transport, timeout: float = 60.0):
        if not model:
            raise ProviderError("Groq model must be configured (GROQ_MODEL); it is not guessed")
        self.api_key, self.model, self.transport, self.timeout = api_key, model, transport, timeout

    def complete(self, system: str, user: str) -> dict:
        body = {"model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        payload = self.transport("https://api.groq.com/openai/v1/chat/completions",
                                 {"Authorization": f"Bearer {self.api_key}"}, body, self.timeout)
        try:
            text = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("unexpected Groq response shape") from None
        return _parse_json_text(text)


def providers_from_env(env) -> list:
    out = []
    if env.get("GEMINI_API_KEY") and env.get("GEMINI_MODEL"):
        out.append(GeminiProvider(env["GEMINI_API_KEY"], env["GEMINI_MODEL"]))
    if env.get("GROQ_API_KEY") and env.get("GROQ_MODEL"):
        out.append(GroqProvider(env["GROQ_API_KEY"], env["GROQ_MODEL"]))
    return out
