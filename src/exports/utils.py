import re
import unicodedata


def safe_filename(title: str, extension: str, fallback: str = "poem") -> str:
    """A file name made only of ASCII letters, digits and dashes, so it is safe in a download
    header and in any file system. Built from the title, never trusted as typed."""
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:80].strip("-")
    return f"{slug or fallback}.{extension}"


def export_key(poem_id, export_id, extension: str) -> str:
    return f"poems/{poem_id}/exports/{export_id}.{extension}"
