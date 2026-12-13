"""PDF to Word (with OCR) on an outgoing letter on a ministry's letterhead,
stamped by a document system: the stamp stays whole where it was printed,
its barcode stays a picture, the top margin starts at the coat of arms, and
the header lines keep their typed spaces and centring."""
import io
import re

import fitz
import fixtures as fx
from conftest import needs_libreoffice
from docx import Document

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
TWIPS = 20 * 72 / 2.54      # twips in a centimetre
STAMP = [text for _, _, text in fx.LETTERHEAD_STAMP_LEFT + fx.LETTERHEAD_STAMP_RIGHT]


def converted(api, files):
    _, data = api.roundtrip(fx.letterhead_pdf(files), "docx-ocr")
    return data, Document(io.BytesIO(data))


def rendered(api, files, data):
    (files / "letterhead-converted.docx").write_bytes(data)
    _, pdf = api.roundtrip(files / "letterhead-converted.docx", "pdf")
    return fitz.open(stream=pdf, filetype="pdf")


def body(doc) -> list:
    """The document's own paragraphs (not those inside text boxes)."""
    return [p for p in doc.paragraphs if p.text.strip()]


def margins(doc) -> dict[str, int]:
    pg = doc.sections[0]._sectPr.find(f"{W}pgMar")
    return {side: int(pg.get(f"{W}{side}")) for side in ("top", "bottom", "left", "right")}


@needs_libreoffice
def test_the_stamp_stays_whole_where_it_was_printed(api, files):
    """Every line of the stamp is a positioned text box: none of them is a
    paragraph of the letter, where it would land on another line."""
    _, doc = converted(api, files)
    texts = " ".join(p.text for p in body(doc))
    for line in STAMP:
        assert line not in texts, line
    boxes = [" ".join(t.text or "" for t in box.iter(f"{W}t"))
             for box in doc.element.body.iter(f"{W}txbxContent")]
    for line in STAMP:
        assert any(line in re.sub(r"\s+", " ", b) for b in boxes), (line, boxes)


def _dark(page, clip: fitz.Rect) -> set[tuple[int, int]]:
    pix = page.get_pixmap(dpi=144, clip=clip, colorspace=fitz.csGRAY)
    return {(i % pix.width, i // pix.width) for i, v in enumerate(pix.samples) if v < 128}
