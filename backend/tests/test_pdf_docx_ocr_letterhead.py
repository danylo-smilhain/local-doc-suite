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
from docx.enum.text import WD_ALIGN_PARAGRAPH
from PIL import Image
from test_body_text import LEFT, RIGHT, full, line
from test_pdf_docx_ocr_layout import lines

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
    for stamped in STAMP:
        assert stamped not in texts, stamped
    boxes = [" ".join(t.text or "" for t in box.iter(f"{W}t"))
             for box in doc.element.body.iter(f"{W}txbxContent")]
    for stamped in STAMP:
        assert any(stamped in re.sub(r"\s+", " ", b) for b in boxes), (stamped, boxes)


@needs_libreoffice
def test_the_page_renders_line_for_line_as_the_pdf(api, files):
    source = fitz.open(fx.letterhead_pdf(files))
    data, _ = converted(api, files)
    page = rendered(api, files, data)
    assert len(page) == 1
    want = sorted((ln for ln in lines(source[0]) if ln[0] != fx.LETTERHEAD_BARCODE[2]),      # bars, a picture
                  key=lambda t: (round(t[3]), t[1]))
    got = sorted(lines(page[0]), key=lambda t: (round(t[3]), t[1]))
    assert [t for t, *_ in got] == [t for t, *_ in want]
    for (text, l0, r0, y0), (_, l1, r1, y1) in zip(want, got):
        assert abs(l1 - l0) < 1.5 and abs(r1 - r0) < 1.5 and abs(y1 - y0) < 2.0, (text, l0, r0, y0, l1, r1, y1)


def _pictures(doc):
    """(rect in pt, image) of every picture placed on the page."""
    from PIL import Image
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    r = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    for anchor in doc.element.body.iter(f"{WP}anchor"):
        x, y = (int(anchor.find(f"{WP}position{k}").find(f"{WP}posOffset").text) / 12700 for k in "HV")
        cx, cy = (int(anchor.find(f"{WP}extent").get(k)) / 12700 for k in ("cx", "cy"))
        blip = next(anchor.iter(f"{a}blip"), None)
        if blip is not None:
            blob = doc.part.related_parts[blip.get(f"{r}embed")].blob
            yield fitz.Rect(x, y, x + cx, y + cy), Image.open(io.BytesIO(blob)).convert("RGBA")


@needs_libreoffice
def test_the_barcode_stays_a_picture(api, files):
    """A barcode font draws bars, not letters: written out as text in
    another font it would be a row of characters. It stays a picture, its
    bars as sharp as the PDF's at 600 dpi (a scanner reads the thinnest)."""
    _, doc = converted(api, files)
    assert fx.LETTERHEAD_BARCODE[2] not in "".join(t.text or "" for t in doc.element.body.iter(f"{W}t"))
    x, y, _ = fx.LETTERHEAD_BARCODE
    rect, image = next((rc, im) for rc, im in _pictures(doc) if rc.contains(fitz.Point(x + 20, y - 5)))
    assert image.width / rect.width * 72 >= 590, (image.size, rect)
    page = fitz.open(fx.letterhead_pdf(files))[0]
    pix = page.get_pixmap(matrix=fitz.Matrix(image.width / rect.width, image.height / rect.height), clip=rect,
                          colorspace=fitz.csGRAY)
    want = {(i % pix.width, i // pix.width) for i, v in enumerate(pix.samples) if v < 128}
    got = {(i % image.width, i // image.width) for i, (red, _, _, alpha) in enumerate(image.getdata())
           if alpha >= 128 and red < 128}
    assert want
    assert len(want & got) >= 0.98 * len(want) and len(got - want) <= 0.02 * len(want), (
        len(want), len(got), len(want & got))


@needs_libreoffice
def test_the_top_margin_starts_at_the_coat_of_arms(api, files):
    """The coat of arms opens the letter: it is the first paragraph's
    picture, centred, and the top margin is its top."""
    _, doc = converted(api, files)
    got = margins(doc)
    for side in ("top", "left", "right"):
        assert abs(got[side] - fx.LETTERHEAD_MARGINS_CM[side] * TWIPS) <= 20, (side, got)
    assert abs(got["bottom"] - got["top"]) <= 20, got       # far from the page's foot: as at the top
    first = doc.paragraphs[0]
    assert first.alignment == WD_ALIGN_PARAGRAPH.CENTER
    inline = list(first._p.iter(f"{WP}inline"))
    assert len(inline) == 1
    cx, cy = (int(inline[0].find(f"{WP}extent").get(k)) / 12700 for k in ("cx", "cy"))
    assert abs(cx - fx.LETTERHEAD_EMBLEM_PT[0]) < 1 and abs(cy - fx.LETTERHEAD_EMBLEM_PT[1]) < 1
    extents = [(int(e.get("cx")) / 12700, int(e.get("cy")) / 12700) for e in doc.element.body.iter(f"{WP}extent")]
    assert sum(abs(w - cx) < 1 and abs(h - cy) < 1 for w, h in extents) == 1      # not placed over it again


def test_pictures_opening_a_page_keep_their_gaps_and_indents():
    """Two head pictures, a centred one and one at an indent under it: each
    a paragraph, the second its indent and the gap between them before it."""
    # imported here, not at the top: app.config reads the storage folder when first imported
    from app.body_text import body_flow
    from app.pdf_layout import _DocxLayoutWriter
    centre = (LEFT + RIGHT) / 2
    pictures = [(centre - 30, 40, centre + 30, 90), (LEFT + 20, 102, LEFT + 60, 122)]
    segments = [full(12, LEFT + 30, 150), full(14, LEFT, 166), line(["end."], LEFT, 182)]
    flow = body_flow(segments, pictures)
    png = io.BytesIO()
    Image.new("RGB", (8, 8), "black").save(png, format="PNG")
    writer = _DocxLayoutWriter(flowing=True)
    writer.new_page(595.0, 842.0)
    writer.add_flow(flow, 595.0, 842.0, [png.getvalue()] * 2)
    paragraphs = writer.doc.paragraphs
    second = paragraphs[1]._p.pPr
    assert int(second.find(f"{W}ind").get(f"{W}left")) == 20 * 20
    before = int(second.find(f"{W}spacing").get(f"{W}before"))
    assert abs(before - (102 - 90) * 20) <= 10, before       # the gap, less the first's 1 pt mark under it


@needs_libreoffice
def test_typed_runs_of_spaces_are_kept(api, files):
    """The number line is set with runs of spaces: every word of it starts
    where it did."""
    data, doc = converted(api, files)
    assert fx.LETTERHEAD_NUMBER_LINE in [p.text for p in body(doc)]

    def words(page):
        line = next(ln for ln in lines(page) if ln[0].startswith("from ____"))
        return [(w[4], w[0]) for w in page.get_text("words") if abs(w[3] - line[3]) < 4]

    want = words(fitz.open(fx.letterhead_pdf(files))[0])
    got = words(rendered(api, files, data)[0])
    assert [w for w, _ in got] == [w for w, _ in want]
    for (word, x0), (_, x1) in zip(want, got):
        assert abs(x1 - x0) <= 2.0, (word, x0, x1)


@needs_libreoffice
def test_a_line_typed_with_spaces_in_front_stays_centred(api, files):
    _, doc = converted(api, files)
    line = next(p for p in body(doc) if "e-mail:" in p.text)
    assert line.alignment == WD_ALIGN_PARAGRAPH.CENTER


def test_a_run_s_letter_spacing_is_the_document_s_not_a_kerning_pair():
    from app.pdf_layout import _letter_spacing
    condensed = [(x * 5.85, x * 5.85 + 6.0) for x in range(8)]        # 0.15 pt closer than the advance
    assert _letter_spacing({"chars": condensed}) == -3
    assert _letter_spacing({"chars": [(0.0, 7.0), (6.4, 13.4)]}) == 0     # "AV": a kerning pair, not spacing
    assert _letter_spacing({"chars": [(x * 6.0, x * 6.0 + 6.0) for x in range(8)]}) == 0


@needs_libreoffice
def test_the_coat_of_arms_shows_whole(api, files):
    """The form's white shading lies under the coat of arms' lower half (the
    PDF paints it first): it stays under it, not over it."""
    data, _ = converted(api, files)
    centre = (fx.LETTERHEAD_LEFT_PT + fx.LETTERHEAD_RIGHT_PT) / 2
    w, h = fx.LETTERHEAD_EMBLEM_PT
    clip = fitz.Rect(centre - w / 2 - 4, 44, centre + w / 2 + 4, 52 + h)

    def dark(page):
        pix = page.get_pixmap(dpi=144, clip=clip, colorspace=fitz.csGRAY)
        return {(i % pix.width, i // pix.width) for i, v in enumerate(pix.samples) if v < 128}

    want = dark(fitz.open(fx.letterhead_pdf(files))[0])
    got = dark(rendered(api, files, data)[0])
    assert want
    assert len(want & got) >= 0.9 * len(want), (len(want), len(got), len(want & got))
