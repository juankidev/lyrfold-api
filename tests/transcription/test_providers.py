import base64
import json

import httpx
import pytest
from pydantic import SecretStr
from src.transcription.claude_provider import ClaudeTranscriptionProvider
from src.transcription.config import TranscriptionConfig
from src.transcription.gemini_provider import GeminiTranscriptionProvider
from src.transcription.llm import parse_reading
from src.transcription.provider import (
    ProviderError,
    ProviderNotConfigured,
    TransientProviderError,
)
from src.transcription.providers import DemoTranscriptionProvider, build_provider
from src.transcription.utils import build_spans

IMAGE = b"\xff\xd8\xff-fake-jpeg-bytes"
POEM = {
    "text": "Marea baja\nsin nombre",
    "doubtful": [{"text": "nombre", "alternatives": ["hombre", "sombre"]}],
}


class Recorder:
    """A fake network: answers with `respond` and remembers the request."""

    def __init__(self, respond) -> None:
        self.respond = respond
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.respond(request)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def claude(recorder: Recorder) -> ClaudeTranscriptionProvider:
    return ClaudeTranscriptionProvider(
        "sk-secret-key", "claude-haiku-5-5", transport=recorder.transport
    )


def gemini(recorder: Recorder) -> GeminiTranscriptionProvider:
    return GeminiTranscriptionProvider(
        "g-secret-key", "gemini-3.5-flash", transport=recorder.transport
    )


def claude_answer(payload=POEM, **extra) -> httpx.Response:
    block = {"type": "text", "text": json.dumps(payload)}
    return httpx.Response(200, json={"content": [block], "stop_reason": "end_turn", **extra})


def gemini_answer(payload=POEM, finish="STOP") -> httpx.Response:
    candidate = {
        "content": {"parts": [{"text": json.dumps(payload)}]},
        "finishReason": finish,
    }
    return httpx.Response(200, json={"candidates": [candidate]})


# ---- the model's answer -----------------------------------------------------------------


def test_doubtful_words_become_uncertain_spans():
    result = parse_reading(POEM)

    [span] = build_spans(result)
    assert result.text[span["start"] : span["end"]] == "nombre"
    assert span["alternatives"] == ["hombre", "sombre"]


def test_an_answer_that_is_not_the_expected_shape_is_rejected_without_echoing_it():
    for bad in ("not json", "[]", {"text": 3}, {"doubtful": []}, '{"text": "x", "doubtful": 5}'):
        with pytest.raises(ProviderError) as error:
            parse_reading(bad)
        assert "not json" not in str(error.value)


def test_a_doubtful_word_that_is_not_in_the_text_is_dropped_later_not_invented():
    result = parse_reading({"text": "hola", "doubtful": [{"text": "adiós", "alternatives": ["x"]}]})

    assert build_spans(result) == []


# ---- Claude -----------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="session")
async def test_claude_sends_the_image_and_returns_the_reading():
    recorder = Recorder(lambda request: claude_answer())

    result = await claude(recorder).transcribe(IMAGE, "image/jpeg")

    assert result.text == "Marea baja\nsin nombre"
    request = recorder.requests[0]
    body = json.loads(request.content)
    assert request.headers["x-api-key"] == "sk-secret-key"
    assert request.headers["anthropic-version"]
    assert body["model"] == "claude-haiku-5-5"
    # Current Claude models reject sampling parameters and forced tool calls.
    assert "temperature" not in body
    assert "tool_choice" not in body
    assert body["output_config"]["format"]["type"] == "json_schema"
    image = body["messages"][0]["content"][0]["source"]
    assert image["media_type"] == "image/jpeg"
    assert base64.b64decode(image["data"]) == IMAGE


@pytest.mark.parametrize("status", [429, 500, 503, 529])
@pytest.mark.asyncio(loop_scope="session")
async def test_claude_rate_limits_and_outages_are_transient(status):
    recorder = Recorder(lambda request: httpx.Response(status, json={"error": "poem text here"}))

    with pytest.raises(TransientProviderError) as error:
        await claude(recorder).transcribe(IMAGE, "image/jpeg")

    assert "poem text" not in str(error.value)


@pytest.mark.parametrize("status", [400, 401, 403, 404])
@pytest.mark.asyncio(loop_scope="session")
async def test_claude_client_errors_are_permanent(status):
    recorder = Recorder(lambda request: httpx.Response(status, json={}))

    with pytest.raises(ProviderError) as error:
        await claude(recorder).transcribe(IMAGE, "image/jpeg")

    assert not isinstance(error.value, TransientProviderError)
    assert "sk-secret-key" not in str(error.value)


@pytest.mark.asyncio(loop_scope="session")
async def test_claude_network_failures_are_transient():
    def fail(request):
        raise httpx.ConnectTimeout("slow")

    with pytest.raises(TransientProviderError):
        await claude(Recorder(fail)).transcribe(IMAGE, "image/jpeg")


@pytest.mark.asyncio(loop_scope="session")
async def test_claude_answers_that_cannot_be_used_are_errors():
    cut = Recorder(lambda r: claude_answer(stop_reason="max_tokens"))
    empty = Recorder(
        lambda r: httpx.Response(200, json={"content": [{"type": "text", "text": "hi"}]})
    )

    for recorder in (cut, empty):
        with pytest.raises(ProviderError):
            await claude(recorder).transcribe(IMAGE, "image/jpeg")


# ---- Gemini -----------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="session")
async def test_gemini_sends_the_image_and_returns_the_reading():
    recorder = Recorder(lambda request: gemini_answer())

    result = await gemini(recorder).transcribe(IMAGE, "image/jpeg")

    assert result.text == "Marea baja\nsin nombre"
    request = recorder.requests[0]
    body = json.loads(request.content)
    assert request.headers["x-goog-api-key"] == "g-secret-key"
    assert "g-secret-key" not in str(request.url)  # never in the URL, so never in a log
    assert "gemini-3.5-flash:generateContent" in str(request.url)
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert "temperature" not in body["generationConfig"]
    inline = body["contents"][0]["parts"][0]["inline_data"]
    assert base64.b64decode(inline["data"]) == IMAGE


@pytest.mark.parametrize("status", [429, 500, 503])
@pytest.mark.asyncio(loop_scope="session")
async def test_gemini_rate_limits_and_outages_are_transient(status):
    recorder = Recorder(lambda request: httpx.Response(status, json={}))

    with pytest.raises(TransientProviderError):
        await gemini(recorder).transcribe(IMAGE, "image/jpeg")


@pytest.mark.asyncio(loop_scope="session")
async def test_gemini_bad_key_is_permanent():
    recorder = Recorder(lambda request: httpx.Response(403, json={}))

    with pytest.raises(ProviderError) as error:
        await gemini(recorder).transcribe(IMAGE, "image/jpeg")

    assert not isinstance(error.value, TransientProviderError)


@pytest.mark.asyncio(loop_scope="session")
async def test_gemini_blocked_cut_or_empty_answers_are_errors():
    answers = [
        httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}),
        httpx.Response(200, json={"candidates": []}),
        gemini_answer(finish="MAX_TOKENS"),
        httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "no json"}]}}]}),
    ]
    for answer in answers:
        with pytest.raises(ProviderError):
            await gemini(Recorder(lambda r, a=answer: a)).transcribe(IMAGE, "image/jpeg")


# ---- choosing a provider ----------------------------------------------------------------


def config(**values) -> TranscriptionConfig:
    return TranscriptionConfig(_env_file=None, **values)


def test_each_provider_is_built_from_its_settings():
    assert isinstance(build_provider(config(PROVIDER="demo")), DemoTranscriptionProvider)
    assert config().PROVIDER == "gemini"  # the default
    assert config().GEMINI_THINKING_LEVEL == "medium"
    claude_config = config(PROVIDER="claude", CLAUDE_API_KEY=SecretStr("k"))
    gemini_config = config(PROVIDER="gemini", GEMINI_API_KEY=SecretStr("k"))
    assert build_provider(claude_config).name == "claude"
    assert build_provider(gemini_config).name == "gemini"


def test_a_provider_without_its_key_says_so():
    for name in ("claude", "gemini"):
        with pytest.raises(ProviderNotConfigured):
            build_provider(config(PROVIDER=name))


def test_keys_do_not_show_in_the_settings_text():
    text = repr(config(PROVIDER="claude", CLAUDE_API_KEY=SecretStr("sk-very-secret")))

    assert "sk-very-secret" not in text


@pytest.mark.asyncio(loop_scope="session")
async def test_a_rejected_request_says_why_without_the_key_or_the_poem():
    error = {"error": {"type": "invalid_request_error", "message": "temperature is not supported"}}
    recorder = Recorder(lambda request: httpx.Response(400, json=error))

    with pytest.raises(ProviderError) as raised:
        await claude(recorder).transcribe(IMAGE, "image/jpeg")

    assert "temperature is not supported" in str(raised.value)
    assert "sk-secret-key" not in str(raised.value)


@pytest.mark.asyncio(loop_scope="session")
async def test_gemini_says_how_the_model_stopped():
    recorder = Recorder(lambda r: gemini_answer(finish="MAX_TOKENS"))

    with pytest.raises(ProviderError) as raised:
        await gemini(recorder).transcribe(IMAGE, "image/jpeg")

    assert "MAX_TOKENS" in str(raised.value)


@pytest.mark.asyncio(loop_scope="session")
async def test_gemini_thinking_level_is_sent_only_when_configured():
    plain = Recorder(lambda r: gemini_answer())
    await gemini(plain).transcribe(IMAGE, "image/jpeg")
    assert "thinkingConfig" not in json.loads(plain.requests[0].content)["generationConfig"]

    tuned = Recorder(lambda r: gemini_answer())
    provider = GeminiTranscriptionProvider(
        "g-secret-key", "gemini-3.5-flash", thinking_level="low", transport=tuned.transport
    )
    await provider.transcribe(IMAGE, "image/jpeg")

    config = json.loads(tuned.requests[0].content)["generationConfig"]
    assert config["thinkingConfig"] == {"thinkingLevel": "low"}
