import io
from xml.sax.saxutils import escape

from PIL import Image as PilImage
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer

from src.exports.document import DocumentData

# ASSUMPTION: the standard Times font, which needs no font file but covers Western European
# scripts only (English, Spanish, Portuguese, French...). Poems in other scripts need an
# embedded font: a known limit until that is a requirement.
FONT = "Times-Roman"

TITLE = ParagraphStyle("title", fontName="Times-Bold", fontSize=24, leading=30, spaceAfter=24)
HEADING = ParagraphStyle("heading", fontName="Times-Bold", fontSize=16, leading=20, spaceAfter=12)
POEM = ParagraphStyle("poem", fontName=FONT, fontSize=13, leading=20, spaceAfter=16)
CAPTION = ParagraphStyle("caption", fontName=FONT, fontSize=10, leading=14, alignment=1)


def render_pdf(doc: DocumentData) -> bytes:
    out = io.BytesIO()
    template = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=2.5 * cm,
        rightMargin=2.5 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
        title=doc.title,
    )
    story: list = [Paragraph(escape(doc.title), TITLE)]

    for stanza in doc.stanzas:
        # Lines are joined with <br/> so they stay one stanza; leading spaces are kept.
        lines = [
            "&nbsp;" * (len(line) - len(line.lstrip(" "))) + escape(line.lstrip(" "))
            for line in stanza
        ]
        story.append(Paragraph("<br/>".join(lines), POEM))

    if doc.pages:
        available_width = A4[0] - 5 * cm
        available_height = A4[1] - 8 * cm
        for page in doc.pages:
            story.append(PageBreak())
            story.append(Paragraph(escape(doc.manuscript_heading), HEADING))
            story.append(Paragraph(escape(page.caption), CAPTION))
            story.append(Spacer(1, 0.4 * cm))
            with PilImage.open(io.BytesIO(page.jpeg)) as picture:
                ratio = picture.height / picture.width
            width = min(available_width, available_height / ratio)
            story.append(Image(io.BytesIO(page.jpeg), width=width, height=width * ratio))

    template.build(story)
    return out.getvalue()
