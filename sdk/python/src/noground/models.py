"""Model connections: any OpenAI-compatible chat API, or Anthropic's Messages API.

noground never uses tool calls. The model writes short action lines as plain text, and every line runs inside the
sandbox the moment it is complete. So a model here only has to stream text.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Optional, Union

import httpx


@dataclass
class Usage:
    """Tokens, the way noground counts them: `input` was not read from cache (cache writes included), `cached` was."""

    input: int = 0
    cached: int = 0
    output: int = 0

    def __iadd__(self, o: "Usage") -> "Usage":
        self.input += o.input
        self.cached += o.cached
        self.output += o.output
        return self

    def as_dict(self) -> dict:
        return {"input": self.input, "cached": self.cached, "output": self.output}


class ModelError(Exception):
    pass


Piece = Union[str, Usage]


class Model:
    """A chat model. Subclasses turn one conversation into a streaming request."""

    def user(self, image_b64: Optional[str], text: str) -> dict:
        raise NotImplementedError

    def assistant(self, text: str) -> dict:
        return {"role": "assistant", "content": text}

    def stream(self, system: str, messages: list[dict]) -> AsyncIterator[Piece]:
        raise NotImplementedError

    async def aclose(self) -> None:
        pass


async def _sse(resp: httpx.Response) -> AsyncIterator[tuple[str, Any]]:
    """Server-sent events as (event name, parsed data)."""
    event = ""
    async for line in resp.aiter_lines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data = line[5:].strip()
            if data == "[DONE]":
                return
            try:
                yield event, json.loads(data)
            except json.JSONDecodeError:
                continue
        elif not line:
            event = ""


async def _check(resp: httpx.Response) -> None:
    if resp.status_code >= 400:
        body = (await resp.aread()).decode(errors="replace")[:500]
        raise ModelError(f"{resp.status_code} from the model API: {body}")


@dataclass
class OpenAI(Model):
    """Any OpenAI-compatible Chat Completions API: OpenAI, OpenRouter, vLLM, llama.cpp, Together, and others.

    `reasoning_effort` is sent only when set; noground's own tests use "low".
    """

    model: str
    api_key: Optional[str] = None
    base_url: str = "https://api.openai.com/v1"
    reasoning_effort: Optional[str] = None
    max_tokens: Optional[int] = None
    headers: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)
    timeout: float = 120.0
    client: Optional[httpx.AsyncClient] = None

    def __post_init__(self) -> None:
        if self.api_key is None:
            self.api_key = os.environ.get("OPENAI_API_KEY", "")
        self._own = self.client is None
        if self.client is None:
            self.client = httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=15.0))

    def user(self, image_b64: Optional[str], text: str) -> dict:
        parts: list[dict] = []
        if image_b64:
            parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}})
        parts.append({"type": "text", "text": text})
        return {"role": "user", "content": parts}

    async def stream(self, system: str, messages: list[dict]) -> AsyncIterator[Piece]:
        body: dict[str, Any] = {"model": self.model, "stream": True, "stream_options": {"include_usage": True},
                                "messages": [{"role": "system", "content": system}, *messages]}
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        if self.max_tokens:
            body["max_completion_tokens"] = self.max_tokens
        body.update(self.extra)
        headers = {"Authorization": f"Bearer {self.api_key}", **self.headers}
        async with self.client.stream("POST", self.base_url.rstrip("/") + "/chat/completions", json=body, headers=headers) as r:
            await _check(r)
            async for _, v in _sse(r):
                if "error" in v:
                    raise ModelError(str(v["error"].get("message", v["error"])))
                for c in v.get("choices") or []:
                    t = (c.get("delta") or {}).get("content")
                    if t:
                        yield t
                u = v.get("usage")
                if u:
                    prompt = u.get("prompt_tokens") or 0
                    cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
                    yield Usage(input=prompt - cached, cached=cached, output=u.get("completion_tokens") or 0)

    async def aclose(self) -> None:
        if self._own and self.client is not None:
            await self.client.aclose()


@dataclass
class Anthropic(Model):
    """Anthropic's Messages API. The instructions and the newest message are marked for caching, so each look
    re-reads the conversation from cache, as in noground."""

    model: str = "claude-sonnet-5-5"
    api_key: Optional[str] = None
    base_url: str = "https://api.anthropic.com"
    max_tokens: int = 1024
    cache: bool = True
    headers: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)
    timeout: float = 120.0
    client: Optional[httpx.AsyncClient] = None

    def __post_init__(self) -> None:
        if self.api_key is None:
            self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        self._own = self.client is None
        if self.client is None:
            self.client = httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=15.0))

    def user(self, image_b64: Optional[str], text: str) -> dict:
        parts: list[dict] = []
        if image_b64:
            parts.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}})
        parts.append({"type": "text", "text": text})
        return {"role": "user", "content": parts}

    def assistant(self, text: str) -> dict:
        # The API refuses an empty assistant turn; a reply that was stopped before it said anything still happened.
        return {"role": "assistant", "content": text or "(stopped)"}

    async def stream(self, system: str, messages: list[dict]) -> AsyncIterator[Piece]:
        msgs = messages
        sys_block: Any = system
        if self.cache:
            sys_block = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
            last = dict(messages[-1])
            content = [dict(p) for p in last["content"]]
            content[-1]["cache_control"] = {"type": "ephemeral"}
            last["content"] = content
            msgs = [*messages[:-1], last]
        body = {"model": self.model, "max_tokens": self.max_tokens, "stream": True, "system": sys_block, "messages": msgs, **self.extra}
        headers = {"x-api-key": self.api_key or "", "anthropic-version": "2023-06-01", **self.headers}
        usage = Usage()
        async with self.client.stream("POST", self.base_url.rstrip("/") + "/v1/messages", json=body, headers=headers) as r:
            await _check(r)
            async for ev, v in _sse(r):
                kind = v.get("type", ev)
                if kind == "content_block_delta" and (v.get("delta") or {}).get("type") == "text_delta":
                    yield v["delta"]["text"]
                elif kind in ("message_start", "message_delta"):
                    u = (v.get("message") or {}).get("usage") if kind == "message_start" else v.get("usage")
                    if u:
                        usage.input = max(usage.input, (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0))
                        usage.cached = max(usage.cached, u.get("cache_read_input_tokens") or 0)
                        usage.output = max(usage.output, u.get("output_tokens") or 0)
                elif kind == "error":
                    raise ModelError(str((v.get("error") or {}).get("message", v)))
        yield usage

    async def aclose(self) -> None:
        if self._own and self.client is not None:
            await self.client.aclose()
