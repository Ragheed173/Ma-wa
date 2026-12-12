"""Gate, limits, retry/fallback and audit around every LLM call. Fails closed: no AI result means a person decides."""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass

from .. import audit
from ..registry import can_send_to_llm
from .providers import ProviderError


class LLMNotAllowed(PermissionError):
    pass


class AIUnavailable(RuntimeError):
    pass


@dataclass
class AIResult:
    provider: str
    data: dict


def assert_llm_allowed(source) -> None:
    if not can_send_to_llm(source):
        raise LLMNotAllowed(f"source {source.id} ({source.license_status}) may not be sent to an external LLM")


class AIClient:
    def __init__(self, providers, db, sleep=time.sleep, max_calls: int = 50, max_input_chars: int = 30_000,
                 attempts: int = 3, backoff: float = 1.0):
        self.providers, self.db, self.sleep = providers, db, sleep
        self.max_calls, self.max_input_chars, self.attempts, self.backoff = max_calls, max_input_chars, attempts, backoff
        self.calls = 0

    def call(self, source, task: str, system: str, user: str) -> AIResult:
        assert_llm_allowed(source)
        if len(user) > self.max_input_chars:
            raise AIUnavailable("input too large for one call")
        if self.calls >= self.max_calls:
            raise AIUnavailable("call limit for this run reached")
        self.calls += 1
        digest = hashlib.sha256((system + "\n" + user).encode("utf-8")).hexdigest()
        prompt_version = hashlib.sha256(system.encode("utf-8")).hexdigest()[:12]
        for provider in self.providers:
            for attempt in range(self.attempts):
                try:
                    data = provider.complete(system, user)
                except ProviderError:
                    if attempt + 1 < self.attempts:
                        self.sleep(self.backoff * 2 ** attempt)
                    continue
                audit.log(self.db, "ai", "ai.call", source.id, {"task": task, "provider": provider.name,
                                                                "input_sha256": digest, "prompt_version": prompt_version})
                return AIResult(provider.name, data)
        audit.log(self.db, "ai", "ai.unavailable", source.id, {"task": task, "input_sha256": digest})
        raise AIUnavailable("all providers failed")
