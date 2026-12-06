import io
import zipfile

from docx import Document
from PIL import Image
from src.exports.document import DocumentData, PageImage, split_stanzas
from src.exports.render_docx import render_docx
from src.exports.render_pdf import render_pdf
from src.exports.utils import safe_filename
from src.manuscripts.utils import prepare_image


def jpeg(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(out, format="PNG")
    return out.getvalue()


def test_blank_lines_split_stanzas_and_nothing_else_is_reflowed():
    text = "uno\n  dos con sangría\n\n\ntres\r\n"

    assert split_stanzas(text) == [["uno", "  dos con sangría"], ["tres"]]


def test_filenames_are_ascii_and_safe():
    assert safe_filename("Marea baja / ¡Ñandú!", "pdf") == "marea-baja-nandu.pdf"
    assert safe_filename("../../etc/passwd", "pdf") == "etc-passwd.pdf"
    assert safe_filename("???", "docx") == "poem.docx"


def test_rotation_turns_clockwise_and_swaps_the_sides():
    image = Image.open(io.BytesIO(prepare_image(jpeg(200, 100), 90, None)))

    assert image.size == (100, 200)


def test_crop_uses_fractions_of_the_photo_as_taken():
    image = Image.open(io.BytesIO(prepare_image(jpeg(200, 100), 0, (0.5, 0.0, 0.5, 1.0))))

    assert image.size == (100, 100)


def test_crop_is_applied_before_rotation():
    image = Image.open(io.BytesIO(prepare_image(jpeg(200, 100), 90, (0.0, 0.0, 0.5, 1.0))))

    assert image.size == (100, 100)


def sample(with_pages: bool) -> DocumentData:
    pages = [PageImage("Page 1", prepare_image(jpeg(300, 200), 0, None))]
    return DocumentData(
        title="Marea",
        stanzas=[["Primera línea", "Segunda línea"], ["Otra estrofa"]],
        manuscript_heading="Original manuscript",
        pages=pages if with_pages else [],
    )


def test_docx_keeps_stanzas_as_paragraphs_with_line_breaks():
    document = Document(io.BytesIO(render_docx(sample(with_pages=False))))

    texts = [p.text for p in document.paragraphs]
    assert texts == ["Marea", "Primera línea\nSegunda línea", "Otra estrofa"]


def test_docx_includes_the_manuscript_pictures_only_when_asked():
    with_pages = zipfile.ZipFile(io.BytesIO(render_docx(sample(with_pages=True))))
    without = zipfile.ZipFile(io.BytesIO(render_docx(sample(with_pages=False))))

    assert any(n.startswith("word/media/") for n in with_pages.namelist())
    assert not any(n.startswith("word/media/") for n in without.namelist())


def test_pdf_is_a_valid_pdf_and_grows_with_the_pictures():
    plain = render_pdf(sample(with_pages=False))
    with_pages = render_pdf(sample(with_pages=True))

    assert plain.startswith(b"%PDF")
    assert with_pages.startswith(b"%PDF")
    assert len(with_pages) > len(plain)


def test_pdf_survives_markup_characters_in_a_poem():
    doc = DocumentData("A & B <i>", [["<b>no es negrita</b> & más"]], "Manuscript")

    assert render_pdf(doc).startswith(b"%PDF")
