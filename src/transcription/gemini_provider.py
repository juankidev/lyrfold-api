import base64

import httpx

from src.transcription import llm
from src.transcription.http import post_json
from src.transcription.provider import ProviderError, TranscriptionResult

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Thinking tokens count against this, so leave plenty of room.
MAX_OUTPUT_TOKENS = 16384


class GeminiTranscriptionProvider:
    """Reads a page with Gemini, asking for a JSON answer. No `temperature`: Google advises
    keeping Gemini 3's default, and lower values can make it loop."""

    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float = 180,
        thinking_level: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._thinking_level = thinking_level
        self._timeout = timeout
        self._transport = transport

    async def transcribe(self, image: bytes, content_type: str) -> TranscriptionResult:
        body = {
            "systemInstruction": {"parts": [{"text": llm.SYSTEM_PROMPT + "\n" + llm.JSON_SHAPE}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "inline_data": {
                                "mime_type": content_type,
                                "data": base64.b64encode(image).decode(),
                            }
                        },
                        {"text": llm.USER_PROMPT},
                    ],
                }
            ],
            "generationConfig": {
                "maxOutputTokens": MAX_OUTPUT_TOKENS,
                "responseMimeType": "application/json",
            },
        }
        if self._thinking_level:
            body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": self._thinking_level}
        # The key goes in a header, never in the URL, so it cannot end up in a log.
        headers = {"x-goog-api-key": self._api_key}
        url = API_URL.format(model=self._model)
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            answer = await post_json(client, url, headers=headers, body=body)

        if answer.get("promptFeedback", {}).get("blockReason"):
            raise ProviderError("The provider refused to read the image.")
        candidates = answer.get("candidates") or []
        if not candidates:
            raise ProviderError("The model did not return a transcription.")
        candidate = candidates[0]
        reason = candidate.get("finishReason")
        if reason not in (None, "STOP"):
            raise ProviderError(f"The model stopped before finishing ({reason}).")
        parts = candidate.get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts)
        if not text:
            raise ProviderError("The model did not return a transcription.")
        return llm.parse_reading(text)
