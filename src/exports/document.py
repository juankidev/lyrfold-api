"""What a document contains, independent of its file format (DOCX and PDF render the same data)."""

from dataclasses import dataclass, field

from src.exports.constants import DEFAULT_LANGUAGE, LABELS


@dataclass(frozen=True)
class PageImage:
    caption: str
    jpeg: bytes


@dataclass(frozen=True)
class DocumentData:
    title: str
    # The poem as the author wrote it: stanzas separated by blank lines, lines kept as they are.
    stanzas: list[list[str]]
    manuscript_heading: str
    pages: list[PageImage] = field(default_factory=list)


def labels_for(language: str) -> dict[str, str]:
    return LABELS.get(language, LABELS[DEFAULT_LANGUAGE])


def split_stanzas(content: str) -> list[list[str]]:
    """Blank lines separate stanzas; every other line break is kept. Nothing is trimmed or
    reflowed: spacing and punctuation are part of the poem (spec, section 5.3)."""
    stanzas: list[list[str]] = []
    current: list[str] = []
    for line in content.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.strip():
            current.append(line.rstrip())
        elif current:
            stanzas.append(current)
            current = []
    if current:
        stanzas.append(current)
    return stanzas
