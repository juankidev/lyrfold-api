from src.transcription.provider import Segment, TranscriptionResult
from src.transcription.utils import build_spans, shift_spans

TEXT = "Te busqué entre los silencios,\ndonde el viento nombró tu ausencia."


def result(*segments: Segment) -> TranscriptionResult:
    return TranscriptionResult(text=TEXT, segments=list(segments))


def test_marks_only_the_words_read_with_low_confidence():
    spans = build_spans(
        result(
            Segment("Te busqué entre los silencios,", 0.97),
            Segment("nombró", 0.61, ("nombre", "hombre")),
        )
    )

    assert spans == [
        {
            "start": TEXT.index("nombró"),
            "end": TEXT.index("nombró") + 6,
            "alternatives": ["nombre", "hombre"],
        }
    ]
    assert TEXT[spans[0]["start"] : spans[0]["end"]] == "nombró"


def test_a_segment_that_is_not_in_the_text_is_ignored_not_invented():
    assert build_spans(result(Segment("palabra inventada", 0.2, ("x",)))) == []


def test_segments_are_found_in_order_so_repeated_words_map_to_the_right_place():
    text = "sombra y sombra"
    spans = build_spans(
        TranscriptionResult(
            text=text,
            segments=[
                Segment("sombra", 0.95),
                Segment("y", 0.95),
                Segment("sombra", 0.4, ("sombre",)),
            ],
        )
    )

    assert spans[0]["start"] == text.rindex("sombra")


def test_cleans_the_alternatives():
    spans = build_spans(
        result(
            Segment(
                "nombró",
                0.5,
                (" nombre ", "nombró", "", "nombre", "a", "b", "c", "d", "e"),
            )
        )
    )

    # No blanks, nothing equal to the written word, no repeats, at most five.
    assert spans[0]["alternatives"] == ["nombre", "a", "b", "c", "d"]


def test_a_stricter_threshold_marks_more():
    r = result(Segment("nombró", 0.8))

    assert build_spans(r) == []
    assert len(build_spans(r, threshold=0.9)) == 1


def test_shifts_offsets_when_a_page_is_placed_after_another():
    assert shift_spans([{"start": 2, "end": 5, "alternatives": ["x"]}], 10) == [
        {"start": 12, "end": 15, "alternatives": ["x"]}
    ]
