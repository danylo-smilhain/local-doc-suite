"""PDF to Word (with OCR) on a page of label and value lines, ragged on
the right, not one of them full: every line flows in a column as wide as
the page's text, and its logo, stamp and signature are pictures of their
own."""
import io

import fixtures as fx
from conftest import needs_libreoffice
from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from test_pdf_docx_ocr_letterhead import W, body, margins


def converted(api, files):
    _, data = api.roundtrip(fx.ragged_pdf(files), "docx-ocr")
    return data, Document(io.BytesIO(data))


def expected() -> list[str]:
    return [label + value for item in fx.RAGGED_LINES if item for label, value in [item]]


@needs_libreoffice
def test_every_line_flows_in_a_column_as_wide_as_the_text(api, files):
    """No line ends at a common right edge: the column is as wide as its
    widest row (the name, set right on the last row), each line a
    paragraph, the wrapped note one paragraph, the name on a right tab."""
    _, doc = converted(api, files)
    got = margins(doc)
    assert abs(got["left"] - fx.RAGGED_LEFT_PT * 20) <= 20 and abs(got["right"] - (595 - fx.RAGGED_RIGHT_PT) * 20) <= 20, got
    texts = [p.text for p in body(doc)]
    for text in expected():
        assert text in texts, (text, texts)
    boxes = " ".join(t.text or "" for box in doc.element.body.iter(f"{W}txbxContent") for t in box.iter(f"{W}t"))
    for label, _ in filter(None, fx.RAGGED_LINES):
        assert label.strip() not in boxes, label
    row = next(p for p in body(doc) if p.text.startswith(fx.RAGGED_SIGNATURE[0]))
    assert row.text == "\t".join(fx.RAGGED_SIGNATURE)
    stops = row.paragraph_format.tab_stops
    assert [s.alignment for s in stops] == [WD_TAB_ALIGNMENT.RIGHT]
    assert abs(stops[0].position.pt - (fx.RAGGED_RIGHT_PT - fx.RAGGED_LEFT_PT)) <= 1.0
