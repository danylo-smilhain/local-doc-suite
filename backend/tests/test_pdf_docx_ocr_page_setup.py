"""PDF to Word (with OCR) on a CV a word processor printed to PDF: the DOCX
gets the document's Page Setup margins back, and its paragraphs with their
alignment, tab stops and bullets, as the original DOCX had them."""
import io
import re

import fitz
import fixtures as fx
from conftest import needs_libreoffice
from docx import Document
from docx.shared import Cm
from test_pdf_docx_ocr_layout import lines

TWIPS = 20 * 72 / 2.54      # twips in a centimetre


def converted(api, files):
    _, data = api.roundtrip(fx.cv_pdf(files), "docx-ocr")
    return data, Document(io.BytesIO(data))


def by_text(doc) -> dict[str, object]:
    """Each paragraph by its text, spaces folded (a tab stays a tab)."""
    return {re.sub(r" +", " ", p.text).strip(): p for p in doc.paragraphs if p.text.strip()}


@needs_libreoffice
def test_the_page_setup_margins_come_back(api, files):
    _, doc = converted(api, files)
    margins = doc.sections[0]._sectPr.find(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pgMar").attrib
    for side, cm in fx.CV_MARGINS_CM.items():
        got = int(margins[f"{{http://schemas.openxmlformats.org/wordprocessingml/2006/main}}{side}"])
        assert abs(got - cm * TWIPS) <= 20, (side, got, round(cm * TWIPS))


@needs_libreoffice
def test_each_paragraph_keeps_its_alignment(api, files):
    """The name and contacts centred, the profile justified, the rest left;
    every one of them a paragraph of the document, none a text box."""
    original = by_text(Document(fx.cv_docx(files, "original.docx")))
    _, doc = converted(api, files)
    got = by_text(doc)
    for text, para in original.items():
        assert text in got, (text, list(got))
        want = para.alignment or 0
        assert (got[text].alignment or 0) == want, (text, got[text].alignment, want)


@needs_libreoffice
def test_a_date_on_the_right_sits_on_a_right_tab_stop(api, files):
    _, doc = converted(api, files)
    got = by_text(doc)
    width = Cm(21.0 - fx.CV_MARGINS_CM["left"] - fx.CV_MARGINS_CM["right"]).twips
    for role, dates in fx.CV_ROLES:
        para = got[f"{role}\t{dates}"]
        stops = para.paragraph_format.tab_stops
        assert [s.alignment for s in stops] == [2]      # WD_TAB_ALIGNMENT.RIGHT
        assert abs(stops[0].position.twips - width) <= 20


@needs_libreoffice
def test_bullets_are_a_list_with_a_hanging_indent(api, files):
    _, doc = converted(api, files)
    got = by_text(doc)
    numbering = doc.part.numbering_part.element
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for item in fx.CV_BULLETS:
        num = got[item]._p.pPr.numPr
        assert num is not None, item
        abstract = next(n.find(f"{w}abstractNumId").get(f"{w}val") for n in numbering.iter(f"{w}num")
                        if n.get(f"{w}numId") == str(num.numId.val))
        level = next(a for a in numbering.iter(f"{w}abstractNum")
                     if a.get(f"{w}abstractNumId") == abstract).find(f"{w}lvl")
        assert level.find(f"{w}numFmt").get(f"{w}val") == "bullet"
        assert level.find(f"{w}lvlText").get(f"{w}val") == "\u2022"
        ind = level.find(f"{w}pPr").find(f"{w}ind")
        left, hanging = int(ind.get(f"{w}left")), int(ind.get(f"{w}hanging"))
        assert abs(left - 284) <= 20 and abs(hanging - 227) <= 20, (left, hanging)
    lists = {got[item]._p.pPr.numPr.numId.val for item in fx.CV_BULLETS}
    assert len(lists) == 1      # one list, as a word processor keeps it: a new item continues it


@needs_libreoffice
def test_the_page_renders_line_for_line_as_the_pdf(api, files):
    source = fitz.open(fx.cv_pdf(files))
    data, _ = converted(api, files)
    (files / "cv-converted.docx").write_bytes(data)
    _, pdf = api.roundtrip(files / "cv-converted.docx", "pdf")
    rendered = fitz.open(stream=pdf, filetype="pdf")
    assert len(rendered) == len(source)
    want = sorted(lines(source[0]), key=lambda t: (round(t[3]), t[1]))
    got = sorted(lines(rendered[0]), key=lambda t: (round(t[3]), t[1]))
    assert [t for t, *_ in got] == [t for t, *_ in want]
    for (_, l0, r0, y0), (_, l1, r1, y1) in zip(want, got):
        assert abs(l1 - l0) < 1.5 and abs(r1 - r0) < 1.5 and abs(y1 - y0) < 2.0, (l0, r0, y0, l1, r1, y1)
