"""PDF to Word (with OCR) on a page of label and value lines, ragged on
the right, not one of them full: every line flows in a column as wide as
the page's text, and its logo, stamp and signature are pictures of their
own."""
import io

import fitz
import fixtures as fx
from conftest import needs_libreoffice
from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from test_pdf_docx_ocr_layout import lines
from test_pdf_docx_ocr_letterhead import W, _pictures, body, margins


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


def renders_line_for_line(api, files, source):
    _, data = api.roundtrip(source, "docx-ocr")
    (files / "ragged-converted.docx").write_bytes(data)
    _, pdf = api.roundtrip(files / "ragged-converted.docx", "pdf")
    page = fitz.open(stream=pdf, filetype="pdf")
    assert len(page) == 1
    want = sorted(lines(fitz.open(source)[0]), key=lambda t: (round(t[3]), t[1]))
    got = sorted(lines(page[0]), key=lambda t: (round(t[3]), t[1]))
    assert [t for t, *_ in got] == [t for t, *_ in want]
    for (text, l0, r0, y0), (_, l1, r1, y1) in zip(want, got):
        assert abs(l1 - l0) < 1.5 and abs(r1 - r0) < 1.5 and abs(y1 - y0) < 2.0, (text, l0, r0, y0, l1, r1, y1)


@needs_libreoffice
def test_the_page_renders_line_for_line_as_the_pdf(api, files):
    renders_line_for_line(api, files, fx.ragged_pdf(files))


@needs_libreoffice
def test_a_font_word_lacks_keeps_every_line_where_it_was(api, files):
    """Set in a font Word lacks (here 14% wider than the Arial it is set
    in), every line still wraps and ends where it did."""
    renders_line_for_line(api, files, fx.ragged_pdf(files, fx.DEJAVU_SANS, "ragged-dejavu.pdf"))


def test_a_run_keeps_its_width_in_word_s_font():
    """Its letters as wide in Word's font at the DOCX size as in the PDF:
    11.25 pt written 11 pt, a font 9% wider than Word's, or the same font
    and size (nothing then); whole twips spread a twip more over the first
    words, cut between words."""
    # imported here, not at the top: app.config reads the storage folder when first imported
    from app.pdf_layout import _flow_fit, _metric_font

    font = _metric_font("sans", True, False)
    text = "Delivered on 01.12.2026 at 10:00 to the warehouse of the customer by the courier of the"

    def run(size, wider=1.0):
        x, chars = 0.0, []
        for ch in text:
            w = font.text_length(ch, fontsize=size) * wider
            chars.append((x, x + w))
            x += w
        return {"text": text, "size": size, "chars": chars, "fam": "sans", "bold": True, "italic": False}

    for size, wider in ((11.25, 1.0), (11.0, 1.09), (9.75, 1.0)):
        r = run(size, wider)
        size_hp = round(size * 2)
        scale, spacing, extra = _flow_fit(r, size_hp)
        got = (font.text_length(text, fontsize=size_hp / 2) * scale / 100
               + (len(text) * spacing + extra) / 20)
        assert abs(got - r["chars"][-1][1]) <= 0.25, (size, wider, scale, spacing, extra)
        assert extra == 0 or text[extra - 1] == " " or extra == len(text)
    assert _flow_fit(run(12.0), 24) == (100, 0, 0)


@needs_libreoffice
def test_the_logo_the_stamp_and_the_signature_are_pictures_of_their_own(api, files):
    """The stamp's white is see-through by a colour key, the signature lies
    over it: each stays a picture where it was, not one picture of the page."""
    _, doc = converted(api, files)
    got = sorted(tuple(round(v) for v in rect) for rect, _ in _pictures(doc))
    want = sorted(tuple(round(v) for v in r) for r in (fx.RAGGED_LOGO_PT, fx.RAGGED_STAMP_PT, fx.RAGGED_SIGN_PT))
    assert len(got) == 3 and all(max(abs(a - b) for a, b in zip(g, w)) <= 1 for g, w in zip(got, want)), got


@needs_libreoffice
def test_a_see_through_stamp_keeps_its_colours(api, files):
    """The stamp (see-through by a colour key) and the signature (soft
    edges) keep their colours as printed: no dark rim where a word
    processor scales them down, none washed out."""
    import numpy as np
    data, _ = converted(api, files)
    (files / "ragged-converted.docx").write_bytes(data)
    _, pdf = api.roundtrip(files / "ragged-converted.docx", "pdf")
    def pixels(page, clip):
        pix = page.get_pixmap(dpi=110, clip=clip)
        return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(int)

    source, page = fitz.open(fx.ragged_pdf(files))[0], fitz.open(stream=pdf, filetype="pdf")[0]
    for name, rect in (("stamp", fx.RAGGED_STAMP_PT), ("signature", fx.RAGGED_SIGN_PT)):
        want, got = pixels(source, fitz.Rect(rect)), pixels(page, fitz.Rect(rect))
        assert abs(want.mean() - got.mean()) <= 1.0, (name, want.mean(), got.mean())


@needs_libreoffice
def test_a_soft_edged_signature_keeps_its_ink_colour_to_its_edges(api, files):
    """Half see-through, its edge pixels are the stroke's colour, not the
    colour times their alpha (darker the clearer)."""
    import numpy as np
    _, doc = converted(api, files)
    image = next(im for rect, im in _pictures(doc) if round(rect.x1) == round(fx.RAGGED_SIGN_PT[2]))
    rgba = np.asarray(image).astype(int)
    edge = (rgba[:, :, 3] > 20) & (rgba[:, :, 3] < 235)
    assert edge.sum() > 100
    assert np.abs(rgba[edge][:, :3].mean(axis=0) - (20, 30, 120)).max() <= 12, rgba[edge][:, :3].mean(axis=0)


def test_clear_pixels_take_the_colour_next_to_them():
    from PIL import Image

    # imported here, not at the top: app.config reads the storage folder when first imported
    from app.pdf_layout import _straight_alpha
    img = Image.new("RGBA", (40, 10), (0, 0, 0, 0))
    for x in range(5, 15):
        img.putpixel((x, 5), (255, 0, 0, 255))      # red
    for x in range(25, 35):
        img.putpixel((x, 5), (0, 0, 255, 255))      # blue
    img.putpixel((20, 5), (64, 0, 0, 128))          # half see-through red, MuPDF's colours times alpha
    out = _straight_alpha(img)
    assert out.getpixel((20, 5))[:3] == (127, 0, 0) and out.getpixel((20, 5))[3] == 128
    assert out.getpixel((4, 5)) == (255, 0, 0, 0) and out.getpixel((36, 5)) == (0, 0, 255, 0)
    assert out.getpixel((10, 5)) == (255, 0, 0, 255)
