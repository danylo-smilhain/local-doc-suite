"""PDF to Word (with OCR) on a typeset letter: the body text becomes the
document's own paragraphs (justified, indented, editable), breaking into the
same lines as the PDF; the header stays where it was; a picture keeps its
transparency. Plain "PDF to Word" keeps its line-by-line text boxes."""
import io
import re
import zipfile

import fitz
import fixtures as fx
import numpy as np
from conftest import needs_libreoffice
from docx import Document


def document_xml(data: bytes) -> str:
    return zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8")


def body_paragraphs(data: bytes):
    """The paragraphs of the document's flow (text boxes are not in it)."""
    return [p for p in Document(io.BytesIO(data)).paragraphs if p.text.strip()]


def lines(page) -> list[tuple[str, float, float, float]]:
    """(text, left, right, baseline) of every line drawn on a page."""
    found = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            chars = [c for s in line["spans"] for c in s["chars"]]
            ink = [c for c in chars if not c["c"].isspace()]
            if ink:
                text = re.sub(r"\s+", " ", "".join(c["c"] for c in chars)).strip()
                found.append((text, ink[0]["bbox"][0], ink[-1]["bbox"][2], ink[0]["origin"][1]))
    return found


def body_lines(page) -> list[tuple[str, float, float, float]]:
    return [ln for ln in lines(page) if ln[1] >= fx.LETTER_LEFT - 2 and abs(ln[2] - ln[1]) > 150]


def test_the_body_text_is_the_document_s_own_paragraphs(api, files):
    _, data = api.roundtrip(fx.letter_pdf(files), "docx-ocr")
    paragraphs = body_paragraphs(data)
    texts = [re.sub(r"\s+", " ", p.text).strip() for p in paragraphs]
    wanted_texts = [re.sub(r"\s+", " ", w) for w in fx.LETTER_PARAGRAPHS + fx.LETTER_PAGE2]
    for wanted in wanted_texts:
        assert wanted in texts, texts
    for p in paragraphs:
        if re.sub(r"\s+", " ", p.text).strip() in wanted_texts:
            ppr = p._p.pPr.xml
            assert '<w:jc w:val="both"/>' in ppr
            first = int(re.search(r'w:firstLine="(\d+)"', ppr).group(1))
            assert abs(first - fx.LETTER_INDENT * 20) <= 20


def test_a_line_broken_by_hand_stays_broken(api, files):
    """Where the PDF breaks a line the next word would have fitted on, the
    paragraph keeps the break (Shift+Enter): the word processor would pull
    the word up otherwise."""
    _, data = api.roundtrip(fx.letter_pdf(files), "docx-ocr")
    paragraphs = body_paragraphs(data)
    broken = [p for p in paragraphs if "the details of the person" in p.text or "by electronic mail" in p.text]
    assert len(broken) == 2
    assert "of the document\nand is signed" in broken[0].text and "electronic mail\nunder the rules" in broken[1].text
    assert not any("\n" in p.text for p in paragraphs if p not in broken)      # no break the PDF did not make


def test_no_letters_are_spaced_apart(api, files):
    """A line kept in its place (the header) is set at its own width: its
    letters are not spaced out to fill a width that a trailing space or a
    justified line's wide spaces made."""
    _, data = api.roundtrip(fx.letter_pdf(files), "docx-ocr")
    xml = document_xml(data)
    assert "<w:spacing w:val=" not in xml and "<w:w w:val=" not in xml


@needs_libreoffice
def test_the_body_breaks_into_the_same_lines_as_the_pdf(api, files):
    source = fitz.open(fx.letter_pdf(files))
    _, data = api.roundtrip(fx.letter_pdf(files), "docx-ocr")
    (files / "letter.docx").write_bytes(data)
    _, pdf = api.roundtrip(files / "letter.docx", "pdf")
    rendered = fitz.open(stream=pdf, filetype="pdf")
    assert len(rendered) == len(source)
    for old, new in zip(source, rendered):
        want, got = body_lines(old), body_lines(new)
        assert [t for t, *_ in got] == [t for t, *_ in want]
        edge = 1.5 + fx.LETTER_JITTER      # the PDF's lines stand off their edges on purpose
        for (_, l0, r0, y0), (_, l1, r1, y1) in zip(want, got):
            assert abs(l1 - l0) < edge and abs(r1 - r0) < edge and abs(y1 - y0) < 2.0, (l0, r0, y0, l1, r1, y1)


@needs_libreoffice
def test_the_header_stays_where_it_was(api, files):
    source = fitz.open(fx.letter_pdf(files))
    _, data = api.roundtrip(fx.letter_pdf(files), "docx-ocr")
    (files / "letter.docx").write_bytes(data)
    _, pdf = api.roundtrip(files / "letter.docx", "pdf")
    rendered = fitz.open(stream=pdf, filetype="pdf")
    want = {t: (l, y) for t, l, _, y in lines(source[0])}
    got = {t: (l, y) for t, l, _, y in lines(rendered[0])}
    for text in fx.LETTER_HEADER:
        assert abs(got[text][0] - want[text][0]) < 1.5 and abs(got[text][1] - want[text][1]) < 2.0


def dark_share(page, rect) -> float:
    pix = page.get_pixmap(dpi=72, clip=fitz.Rect(*rect), colorspace=fitz.csGRAY)
    return float((np.frombuffer(pix.samples, np.uint8) < 128).mean())


@needs_libreoffice
def test_a_picture_shown_through_its_mask_is_not_black(api, files):
    """A stamp as such letters carry it: a black JPEG whose soft mask lets
    only the QR square and the text through."""
    source = fitz.open(fx.letter_pdf(files))
    _, data = api.roundtrip(fx.letter_pdf(files), "docx-ocr")
    (files / "letter.docx").write_bytes(data)
    _, pdf = api.roundtrip(files / "letter.docx", "pdf")
    rendered = fitz.open(stream=pdf, filetype="pdf")
    want = dark_share(source[0], fx.LETTER_STAMP_PT)
    assert want < 0.4
    assert abs(dark_share(rendered[0], fx.LETTER_STAMP_PT) - want) < 0.1


def test_plain_pdf_to_word_keeps_its_text_boxes(api, files):
    """The other tool is left as it was: every line a text box."""
    _, data = api.roundtrip(fx.letter_pdf(files), "docx")
    texts = [re.sub(r"\s+", " ", p.text).strip() for p in body_paragraphs(data)]
    assert not any(t in texts for t in fx.LETTER_PARAGRAPHS)
    assert document_xml(data).count("<w:txbxContent>") > 10


@needs_libreoffice
def test_every_body_line_can_be_seen(api, files):
    """Boxes the PDF paints under the words (white shading, as Word prints
    it) stay under the text: the body is now the document's own text, and
    an object in front of it would hide it."""
    source = fitz.open(fx.letter_pdf(files))
    _, data = api.roundtrip(fx.letter_pdf(files), "docx-ocr")
    (files / "letter.docx").write_bytes(data)
    _, pdf = api.roundtrip(files / "letter.docx", "pdf")
    rendered = fitz.open(stream=pdf, filetype="pdf")
    for old, new in zip(source, rendered):
        for _, left, right, base in body_lines(old):
            box = (left, base - fx.LETTER_SIZE * 0.8, right, base + 2)
            assert dark_share(new, box) > 0.5 * dark_share(old, box), (new.number, base)
