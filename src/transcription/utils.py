from typing import Any

from src.transcription.constants import MAX_ALTERNATIVES, UNCERTAIN_BELOW
from src.transcription.provider import TranscriptionResult


def build_spans(
    result: TranscriptionResult, threshold: float = UNCERTAIN_BELOW
) -> list[dict[str, Any]]:
    """Turns the provider's low-confidence segments into character ranges of `result.text`.

    The provider's answer is validated, not trusted: a segment that does not appear in the
    text (in order) is ignored, and alternatives are cleaned (no empty ones, none equal to
    the written word, no repeats, at most MAX_ALTERNATIVES).
    """
    spans: list[dict[str, Any]] = []
    cursor = 0
    for segment in result.segments:
        if not segment.text:
            continue
        start = result.text.find(segment.text, cursor)
        if start == -1:
            continue
        end = start + len(segment.text)
        cursor = end
        if segment.confidence >= threshold:
            continue
        seen: list[str] = []
        for alternative in segment.alternatives:
            cleaned = alternative.strip()
            if cleaned and cleaned != segment.text and cleaned not in seen:
                seen.append(cleaned)
        spans.append({"start": start, "end": end, "alternatives": seen[:MAX_ALTERNATIVES]})
    return spans


def shift_spans(spans: list[dict[str, Any]], offset: int) -> list[dict[str, Any]]:
    return [
        {**span, "start": span["start"] + offset, "end": span["end"] + offset} for span in spans
    ]
