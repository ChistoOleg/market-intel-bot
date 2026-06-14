from __future__ import annotations

import asyncio
import json
import random

import anthropic

from app.logging_conf import get_logger

logger = get_logger(__name__)

_NON_RETRY_STATUS = {400, 401, 403, 404, 422}


class LLMEngine:
    def __init__(
        self,
        api_key: str,
        *,
        digest_model: str,
        classify_model: str,
        retries: int = 3,
        digest_max_tokens: int = 1200,
        classify_max_tokens: int = 500,
    ) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self.digest_model = digest_model
        self.classify_model = classify_model
        self.digest_max_tokens = digest_max_tokens
        self.classify_max_tokens = classify_max_tokens
        self._retries = retries

    async def complete(self, *, model: str, system: str, user: str, max_tokens: int) -> str:
        attempt = 0
        while True:
            try:
                message = await self._client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=system,
                    messages=[{"role": "user", "content": user}],
                )
                return self._extract_text(message)
            except anthropic.APIStatusError as exc:
                if exc.status_code in _NON_RETRY_STATUS:
                    raise
                attempt += 1
                if attempt > self._retries:
                    raise
                await asyncio.sleep(self._backoff(attempt))
            except anthropic.APIConnectionError:
                attempt += 1
                if attempt > self._retries:
                    raise
                await asyncio.sleep(self._backoff(attempt))

    @staticmethod
    def _backoff(attempt: int) -> float:
        return min(8.0, 0.5 * (2 ** (attempt - 1))) + random.uniform(0.0, 0.5)

    @staticmethod
    def _extract_text(message) -> str:
        parts: list[str] = []
        for block in getattr(message, "content", []) or []:
            if getattr(block, "type", None) == "text":
                parts.append(block.text)
        return "".join(parts).strip()

    @staticmethod
    def parse_json(text: str):
        if not text:
            return None
        cleaned = text.strip()
        if "```" in cleaned:
            cleaned = cleaned.replace("```json", "```")
            for segment in cleaned.split("```"):
                if "{" in segment and "}" in segment:
                    cleaned = segment
                    break
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        try:
            return json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            return None

    async def aclose(self) -> None:
        for method in ("close", "aclose"):
            fn = getattr(self._client, method, None)
            if fn is None:
                continue
            try:
                result = fn()
                if asyncio.iscoroutine(result):
                    await result
                return
            except Exception:
                return
