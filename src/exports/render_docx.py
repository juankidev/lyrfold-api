import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from src.exports.document import DocumentData


def render_docx(doc: DocumentData) -> bytes:
    document = Document()
    document.core_properties.title = doc.title

    document.add_heading(doc.title, level=1)

    for stanza in doc.stanzas:
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(14)
        for index, line in enumerate(stanza):
            run = paragraph.add_run(line)
            if index < len(stanza) - 1:
                run.add_break()  # a line break, not a new paragraph: the stanza stays together

    if doc.pages:
        document.add_page_break()
        document.add_heading(doc.manuscript_heading, level=2)
        for index, page in enumerate(doc.pages):
            if index:
                document.add_page_break()
            caption = document.add_paragraph(page.caption)
            caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
            picture = document.add_paragraph()
            picture.alignment = WD_ALIGN_PARAGRAPH.CENTER
            picture.add_run().add_picture(io.BytesIO(page.jpeg), width=Cm(14))

    out = io.BytesIO()
    document.save(out)
    return out.getvalue()
