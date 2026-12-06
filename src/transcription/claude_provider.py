import base64

import httpx

from src.transcription import llm
from src.transcription.http import post_json
from src.transcription.provider import ProviderError, TranscriptionResult

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
# Thinking tokens count against this, so leave room for them.
MAX_OUTPUT_TOKENS = 8192


class ClaudeTranscriptionProvider:
    """Reads a page with Claude. The answer is constrained to `llm.READING_SCHEMA` with
    structured outputs.

    No `temperature`: current Claude models reject sampling parameters. No forced tool call:
    current models reject it too, and it clashes with thinking."""

    name = "claude"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float = 180,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._transport = transport

    async def transcribe(self, image: bytes, content_type: str) -> TranscriptionResult:
        body = {
            "model": self._model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "output_config": {
                "effort": "low",  # reading a page needs little reasoning: faster and cheaper
                "format": {"type": "json_schema", "schema": llm.READING_SCHEMA},
            },
            "system": llm.SYSTEM_PROMPT,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": content_type,
                                "data": base64.b64encode(image).decode(),
                            },
                        },
                        {"type": "text", "text": llm.USER_PROMPT},
                    ],
                }
            ],
        }
        headers = {"x-api-key": self._api_key, "anthropic-version": API_VERSION}
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            answer = await post_json(client, API_URL, headers=headers, body=body)

        if answer.get("stop_reason") in {"max_tokens", "refusal"}:
            raise ProviderError(
                f"The model stopped before finishing ({answer.get('stop_reason')})."
            )
        text = "".join(
            block.get("text", "")
            for block in answer.get("content", [])
            if block.get("type") == "text"
        )
        if not text:
            raise ProviderError("The model did not return a transcription.")
        return llm.parse_reading(text)
