"""LM Studio backend: thin wrapper over its OpenAI-compatible API.

Only communication lives here — no prompt or conversation logic.
"""

from collections.abc import Iterator

from openai import OpenAI


class LMStudioBackend:
    def __init__(
        self,
        base_url: str = "http://localhost:1234/v1",
        api_key: str = "lm-studio",
        model: str | None = None,
        temperature: float = 0.7,
        enable_thinking: bool = False,
        max_tokens: int | None = None,
    ):
        self.client = OpenAI(base_url=base_url, api_key=api_key)
        self._model = model
        self.temperature = temperature
        # Mutable at runtime (e.g. via /think): off = fast replies, on = reasoning.
        self.enable_thinking = enable_thinking
        # Hard cap on generated tokens: a seatbelt against multi-minute runaways
        # (some models ignore enable_thinking and reason for thousands of tokens).
        self.max_tokens = max_tokens
        # Populated after each stream() so callers can report tokens/sec.
        self.last_usage = None

    def list_models(self):
        return self.client.models.list()

    @property
    def model(self) -> str:
        """Configured model, or the first one LM Studio has loaded."""
        if self._model:
            return self._model
        return self.list_models().data[0].id

    def _extra_body(self) -> dict:
        # Qwen3.x reasons silently unless told not to; this suppresses it.
        # Harmless for models whose chat template ignores the flag.
        # LM Studio does NOT honor chat_template_kwargs for qwen3.5-4b / gemma-4
        # GGUF (measured 2026-11-27: 152/160 tokens spent reasoning, empty reply);
        # it does honor reasoning_effort="none" (0 reasoning tokens). Send both.
        if self.enable_thinking:
            return {}
        return {"chat_template_kwargs": {"enable_thinking": False},
                "reasoning_effort": "none"}

    def chat(self, messages: list[dict]) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            extra_body=self._extra_body(),
        )
        return response.choices[0].message.content

    def stream(self, messages: list[dict]) -> Iterator[str]:
        """Yield content deltas as they arrive; store token usage on completion."""
        self.last_usage = None
        stream = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            stream=True,
            stream_options={"include_usage": True},
            extra_body=self._extra_body(),
        )
        for chunk in stream:
            if chunk.usage is not None:
                self.last_usage = chunk.usage
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
