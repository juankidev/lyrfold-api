"""Reads the same photos with each configured provider, side by side.

    uv run python -m scripts.compare_providers page1.jpg page2.jpg [--provider claude]

Keys come from the same settings as the app (`TRANSCRIPTION_CLAUDE_API_KEY`,
`TRANSCRIPTION_GEMINI_API_KEY`). Each call is a real, billed request. The photos are prepared
like the worker does (shrunk to 2000 px), and the poems are printed on this terminal only.
"""

import argparse
import asyncio
import time
from pathlib import Path

from src.manuscripts.utils import prepare_image
from src.transcription.config import TranscriptionConfig, transcription_settings
from src.transcription.provider import ProviderError, TransientProviderError
from src.transcription.providers import build_provider
from src.transcription.utils import build_spans

RETRIES = 4  # a busy provider (503, 429) usually recovers within a minute or two


async def transcribe_with_retries(provider, image: bytes, name: str):
    for attempt in range(1, RETRIES + 1):
        try:
            return await provider.transcribe(image, "image/jpeg")
        except TransientProviderError as exc:
            if attempt == RETRIES:
                raise
            wait = 15 * attempt
            print(f"  {name}: {exc} Retrying in {wait} s ({attempt}/{RETRIES - 1})...")
            await asyncio.sleep(wait)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("photos", nargs="+", type=Path)
    parser.add_argument("--provider", action="append", choices=["claude", "gemini"])
    args = parser.parse_args()

    names = args.provider or ["claude", "gemini"]
    for photo in args.photos:
        image = prepare_image(photo.read_bytes(), 0, None)
        print(f"\n=== {photo.name} ({len(image) // 1024} KB sent) ===")
        for name in names:
            config = TranscriptionConfig(
                **{**transcription_settings.model_dump(), "PROVIDER": name}
            )
            try:
                provider = build_provider(config)
            except ProviderError as exc:
                print(f"\n--- {name}: skipped ({exc})")
                continue
            started = time.perf_counter()
            try:
                result = await transcribe_with_retries(provider, image, name)
            except ProviderError as exc:
                print(f"\n--- {name}: failed ({type(exc).__name__}: {exc})")
                continue
            seconds = time.perf_counter() - started
            doubtful = [result.text[s["start"] : s["end"]] for s in build_spans(result)]
            print(f"\n--- {name}: {seconds:.1f} s, {len(doubtful)} doubtful word(s) {doubtful}")
            print(result.text)


if __name__ == "__main__":
    asyncio.run(main())
