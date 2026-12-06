import io
import uuid

from fastapi import Request
from PIL import Image, ImageOps

# Pictures made from a photo are shrunk to this many pixels on the long side.
MAX_IMAGE_SIDE = 2000


def sniff_image_type(data: bytes) -> str | None:
    """The real type of an image, from its first bytes. `None` when it is not a supported one."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def image_url(request: Request, page_id: uuid.UUID) -> str:
    """Photos are served by this API, so storage credentials never reach the browser."""
    return str(request.url_for("get_page_image", page_id=str(page_id)))


def original_key(poem_id: uuid.UUID, page_id: uuid.UUID, extension: str) -> str:
    """Where the original photo lives (spec, section 17). Built only from ids we generated,
    never from a user-provided name."""
    return f"poems/{poem_id}/pages/{page_id}/original.{extension}"


def prepare_image(
    data: bytes,
    rotation: int,
    crop: tuple[float, float, float, float] | None,
    max_side: int = MAX_IMAGE_SIDE,
) -> bytes:
    """The manuscript photo as the author arranged it: turned and cropped, as a JPEG.

    A new, smaller picture made for a document or for the reader model. The stored original
    is never touched.
    `crop` is (x, y, width, height) as fractions of the photo as taken, before turning.
    """
    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source)  # what browsers show: honour the camera's turn
        image = image.convert("RGB")
        if crop is not None:
            x, y, width, height = crop
            w, h = image.size
            box = (round(x * w), round(y * h), round((x + width) * w), round((y + height) * h))
            image = image.crop(box)
        if rotation % 360:
            image = image.rotate(-rotation, expand=True)  # Pillow turns counter-clockwise
        image.thumbnail((max_side, max_side))
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=85)
        return out.getvalue()
