"""One streaming Chat Completions request per trial, with fixed cloud destinations."""

import json
from dataclasses import dataclass
from time import perf_counter

import httpx


@dataclass(frozen=True)
class Target:
    provider: str
    model: str
    size: str = ""

    @property
    def key_name(self) -> str:
        return f"{self.provider.upper()}_API_KEY"

    @property
    def group(self) -> str:
        return "4-8B" if self.size in {"4B", "5B", "6B", "7B", "8B"} else "reference"


BASES = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "ollama": "https://ollama.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}
TARGETS = {
    "gemma": Target("openrouter", "google/gemma-3-4b-it", "4B"),
    "llama": Target("openrouter", "meta-llama/llama-3.1-8b-instruct", "8B"),
    "ministral": Target("openrouter", "mistralai/ministral-8b-2512", "8B"),
    "granite": Target("openrouter", "ibm-granite/granite-4.2-8b", "8B"),
    "qwen": Target("openrouter", "qwen/qwen3-vl-8b-instruct", "8B"),
    "command": Target("openrouter", "cohere/command-r7b-12-2024", "7B"),
    "gptoss": Target("openrouter", "openai/gpt-oss-20b", "20B"),
    "gemini": Target("gemini", "gemini-3.1-flash-lite"),
    "ollama": Target("ollama", "gpt-oss:20b"),
    "claude": Target("openrouter", "anthropic/claude-haiku-4.5"),
    "openai": Target("openrouter", "openai/gpt-5.4-mini"),
    "grok": Target("openrouter", "x-ai/grok-4.7"),
}
EFFORT = {"granite": "none", "gptoss": "low"}


@dataclass
class Reply:
    status: str
    text: str = ""
    first_ms: float | None = None
    elapsed_ms: float | None = None
    served_model: str = ""
    upstream: str = ""
    headers_ms: float | None = None
    last_text_ms: float | None = None
    max_gap_ms: float | None = None
    visible_chunks: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    cached_tokens: int | None = None
    cost_usd: float | None = None

    def record_usage(self, usage: dict) -> None:
        """Read only numeric usage metadata, leaving unreported fields blank."""
        for field, value in (
            ("prompt_tokens", usage.get("prompt_tokens")),
            ("completion_tokens", usage.get("completion_tokens")),
            ("cost_usd", usage.get("cost")),
            (
                "reasoning_tokens",
                (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            ),
            (
                "cached_tokens",
                (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
            ),
        ):
            if type(value) in (int, float) and value >= 0:
                setattr(self, field, value)

    def metrics(self) -> dict:
        def ms(value):
            return round(float(value), 3) if value is not None else None

        def per_second(amount):
            if self.status == "ok" and amount is not None and self.elapsed_ms:
                return round(1000 * amount / self.elapsed_ms, 3)
            return None

        return {
            "headers_ms": ms(self.headers_ms),
            "first_ms": ms(self.first_ms),
            "last_text_ms": ms(self.last_text_ms),
            "elapsed_ms": ms(self.elapsed_ms),
            "max_gap_ms": ms(self.max_gap_ms),
            "visible_chunks": self.visible_chunks,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "cached_tokens": self.cached_tokens,
            "cost_usd": self.cost_usd,
            "completion_tokens_per_s": per_second(self.completion_tokens),
            "chars_per_s": per_second(len(self.text)),
        }


def measure(
    client: httpx.Client,
    target: Target,
    key: str,
    messages: list,
    limit: int,
    *,
    json_mode: bool = False,
) -> Reply:
    """Time first visible text and completion. Never return HTTP error bodies."""
    payload = {
        "model": target.model,
        "messages": messages,
        "stream": True,
        "max_tokens": limit,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if target.provider == "openrouter":
        payload["stream_options"] = {"include_usage": True}
        for name, effort in EFFORT.items():
            if target == TARGETS[name]:
                payload["reasoning"] = {"effort": effort}
    url = BASES[target.provider] + "/chat/completions"
    headers = {"Authorization": f"Bearer {key}"}
    reply = Reply("incomplete")
    parts = []
    start = perf_counter()
    try:
        with client.stream("POST", url, headers=headers, json=payload) as response:
            reply.headers_ms = (perf_counter() - start) * 1000
            if response.status_code != 200:
                reply.status = f"http_{response.status_code}"
                return reply
            for line in response.iter_lines():
                # Skip SSE comments, keep-alives and metadata-only chunks.
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    if reply.status == "incomplete":
                        reply.status = "ok"
                    break
                chunk = json.loads(data)
                if chunk.get("error"):
                    reply.status = "stream_error"
                    break
                reply.served_model = chunk.get("model") or reply.served_model
                reply.upstream = chunk.get("provider") or reply.upstream
                if isinstance(chunk.get("usage"), dict):
                    reply.record_usage(chunk["usage"])
                if reply.status in ("non_stop", "truncated") or not chunk.get(
                    "choices"
                ):
                    continue
                choice = chunk["choices"][0]
                content = choice.get("delta", {}).get("content")
                if content:
                    if not isinstance(content, str):
                        raise ValueError("Invalid content")
                    if content.strip():
                        now = (perf_counter() - start) * 1000
                        if reply.first_ms is None:
                            reply.first_ms = now
                        if reply.last_text_ms is not None:
                            reply.max_gap_ms = max(
                                reply.max_gap_ms or 0, now - reply.last_text_ms
                            )
                        reply.last_text_ms = now
                        reply.visible_chunks += 1
                    parts.append(content)
                finish = choice.get("finish_reason")
                if finish:
                    if finish != "stop":
                        reply.status = "truncated" if finish == "length" else "non_stop"
                        # Some providers send usage after the finish reason.
                        continue
                    reply.status = "ok"
            if reply.status == "ok" and reply.first_ms is None:
                reply.status = "empty"
            reply.text = "".join(parts)
    except httpx.TimeoutException:
        reply.status = "timeout"
    except httpx.HTTPError:
        reply.status = "network_error"
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        reply.status = "invalid_stream"
    finally:
        reply.elapsed_ms = (perf_counter() - start) * 1000
    return reply
