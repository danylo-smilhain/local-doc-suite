"""PDF to EPUB keeps the pages as they are: a fixed-layout EPUB, one page
of the PDF to one page of the book, its text where it was, in the PDF's own
fonts and sizes, with its pictures and rules. EPUB to PDF turns such a book
back into the same pages."""
import io
import re
import zipfile
from xml.etree import ElementTree as ET

import fitz
import fixtures as fx
import numpy as np

OPF = "{http://www.idpf.org/2007/opf}"
DC = "{http://purl.org/dc/elements/1.1/}"


def epub_parts(data: bytes) -> dict[str, bytes]:
    book = zipfile.ZipFile(io.BytesIO(data))
    assert book.namelist()[0] == "mimetype" and book.read("mimetype") == b"application/epub+zip"
    return {name: book.read(name) for name in book.namelist()}


def opf_of(parts):
    return ET.fromstring(next(parts[n] for n in parts if n.endswith(".opf")))


def plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def nav_titles(parts) -> list[tuple[int, str]]:
    """(depth, title) of every entry of the table of contents."""
    nav = next(parts[n] for n in parts if n.endswith("nav.xhtml")).decode()
    toc = nav[nav.index('epub:type="toc"'):]
    toc = toc[:toc.index("</nav>")]
    found, depth = [], 0
    for tag in re.finditer(r"<(/?)ol[^>]*>|<a [^>]*>(.*?)</a>", toc, re.DOTALL):
        if tag.group(2) is not None:
            found.append((depth, plain(tag.group(2)).strip()))
        else:
            depth += -1 if tag.group(1) else 1
    return found


def spine_pages(parts) -> list[str]:
    opf = opf_of(parts)
    items = {i.get("id"): i.get("href") for i in opf.iter(f"{OPF}item")}
    return [items[r.get("idref")] for r in opf.iter(f"{OPF}itemref")]


def page_part(parts, href: str) -> str:
    return next(parts[n] for n in parts if n.endswith("/" + href) or n == href).decode()


def test_pdf_to_epub_is_a_fixed_layout_book_with_a_page_for_each_page(api, files):
    source = fitz.open(fx.typeset_pdf(files))
    _, data = api.roundtrip(fx.typeset_pdf(files), "epub")
    parts = epub_parts(data)
    opf = opf_of(parts)
    layout = [m.text for m in opf.iter(f"{OPF}meta") if m.get("property") == "rendition:layout"]
    assert layout == ["pre-paginated"]
    pages = spine_pages(parts)
    assert len(pages) == len(source)
    for page, href in zip(source, pages):
        xhtml = page_part(parts, href)
        width, height = re.search(r'name="viewport" content="width=(\d+), height=(\d+)"', xhtml).groups()
        assert (int(width), int(height)) == (round(page.rect.width), round(page.rect.height))


def test_pdf_to_epub_keeps_the_text_as_text_in_the_pdf_s_own_fonts(api, files):
    """The words can be searched and selected, and the fonts the PDF carries
    go into the book."""
    _, data = api.roundtrip(fx.typeset_pdf(files), "epub")
    parts = epub_parts(data)
    first = plain(page_part(parts, spine_pages(parts)[0]))
    assert "Office fittings are typeset by hand with care," in first
    fonts = [i for i in opf_of(parts).iter(f"{OPF}item") if i.get("media-type", "").startswith("font/")]
    assert len(fonts) == 5      # roman, bold, italic, sans twice (CID and simple); Helvetica is not in the file
    families = re.findall(r'<text [^>]*font-family="([^"]+)"', page_part(parts, spine_pages(parts)[0]))
    book_fonts = {i.get("id") for i in fonts}
    assert sum(f in book_fonts for f in families) == len(families) - 1      # all but the Helvetica line


def test_pdf_to_epub_keeps_title_author_cover_and_bookmarks(api, files):
    _, data = api.roundtrip(fx.typeset_pdf(files), "epub")
    parts = epub_parts(data)
    opf = opf_of(parts)
    assert opf.find(f".//{DC}title").text == fx.TYPESET_TITLE
    assert opf.find(f".//{DC}creator").text == fx.BOOK_AUTHOR
    assert [i for i in opf.iter(f"{OPF}item") if "cover-image" in (i.get("properties") or "")]
    assert nav_titles(parts) == [(1, "Chapter 1"), (2, "Inside"), (1, "Chapter 3")]


def back_to_pdf(api, files, source):
    _, epub = api.roundtrip(source, "epub")
    (files / "back.epub").write_bytes(epub)
    _, pdf = api.roundtrip(files / "back.epub", "pdf")
    return fitz.open(stream=pdf, filetype="pdf")


def letters(page) -> tuple[str, np.ndarray, np.ndarray]:
    """The page's characters, the point each is drawn at, and whether its
    font is one the file carries."""
    spans = [s for b in page.get_text("rawdict")["blocks"] for line in b.get("lines", []) for s in line["spans"]]
    chars = [(c, "Helvetica" not in s["font"]) for s in spans for c in s["chars"]]
    return ("".join(c["c"] for c, _ in chars), np.array([c["origin"] for c, _ in chars]),
            np.array([carried for _, carried in chars]))


def base_fonts(page) -> set[str]:
    return {f[3].split("+")[-1] for f in page.get_fonts()}


def picture(page) -> np.ndarray:
    pix = page.get_pixmap(dpi=72, colorspace=fitz.csGRAY)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).astype(int)


def test_epub_back_to_pdf_gives_the_same_pages(api, files):
    """Same number of pages, each the same size, each letter where it was,
    in the same font, and the page looks the same."""
    source = fitz.open(fx.typeset_pdf(files))
    back = back_to_pdf(api, files, fx.typeset_pdf(files))
    assert len(back) == len(source)
    for old, new in zip(source, back):
        assert new.rect == old.rect
        (old_text, old_at, carried), (new_text, new_at, _) = letters(old), letters(new)
        assert new_text == old_text
        off = np.abs(new_at - old_at).max(axis=1)
        assert off[carried].max() < 0.05      # in the book's own fonts: where they were
        assert off.max() < 0.25               # a stand-in font's widths differ a little
        assert base_fonts(old) - {"Helvetica"} <= base_fonts(new)
        a, b = picture(old), picture(new)
        assert a.shape == b.shape and np.abs(a - b).mean() < 1.5, np.abs(a - b).mean()
    assert back.get_toc() == source.get_toc()
    assert back.metadata["title"] == fx.TYPESET_TITLE


def worst_spot(a: np.ndarray, b: np.ndarray, block: int = 8) -> float:
    """The largest mean difference over any small square of the page: a
    glyph drawn short or missing shows here, however small the glyph."""
    h, w = (a.shape[0] // block) * block, (a.shape[1] // block) * block
    diff = np.abs(a[:h, :w] - b[:h, :w]).reshape(h // block, block, w // block, block)
    return float(diff.mean(axis=(1, 3)).max())


def test_a_glyph_stretched_by_its_matrix_stays_stretched(api, files):
    """A header's bar set as a glyph seven points wide and sixteen high."""
    source = fitz.open(fx.typeset_pdf(files))
    back = back_to_pdf(api, files, fx.typeset_pdf(files))
    for old, new in zip(source, back):
        assert worst_spot(picture(old), picture(new)) < 20


def test_a_book_with_pages_of_pictures_comes_back_with_them(api, files):
    """The cover page of book_pdf is a picture only: it comes back as it was."""
    source = fitz.open(fx.book_pdf(files))
    back = back_to_pdf(api, files, fx.book_pdf(files))
    assert len(back) == len(source)
    a, b = picture(source[0]), picture(back[0])
    assert np.abs(a - b).mean() < 1.5



def test_a_picture_keeps_its_colour_profile(api, files):
    """A reader shows a picture's colours as the PDF does only if the
    picture brings its colour profile along (a cover in Adobe RGB, say)."""
    import base64

    from PIL import Image
    _, data = api.roundtrip(fx.typeset_pdf(files), "epub")
    parts = epub_parts(data)
    pictures = [Image.open(io.BytesIO(base64.b64decode(re.sub(r"\s", "", b64))))
                for b64 in re.findall(r"data:image/jpeg;base64,([^\"]+)", page_part(parts, spine_pages(parts)[0]))]
    assert [p.info.get("icc_profile") for p in pictures] == [fx.wide_gamut_icc()]


def traced(page) -> dict[str, list]:
    """Each traced span's text -> (its glyphs, its kind: 3 is invisible)."""
    return {"".join(chr(c[0]) for c in s["chars"]): ([c[1] for c in s["chars"]], s["type"]) for s in page.get_texttrace()}


def test_a_ligature_reads_as_its_letters_and_is_drawn_as_one_glyph(api, files):
    """In the book the word is text a reader can find; its font makes the
    ligature again (liga); the PDF made back draws the ligature glyph."""
    from fontTools.ttLib import TTFont
    _, data = api.roundtrip(fx.typeset_pdf(files), "epub")
    parts = epub_parts(data)
    page = page_part(parts, spine_pages(parts)[0])
    assert fx.TYPESET_LIGATURE_WORD in plain(re.sub(r"</?tspan[^>]*>", "", page))      # a reader reads on across pieces
    family = re.search(r'font-family="([^"]+)"[^>]*><tspan[^>]*>profi</tspan>', page).group(1)
    font = TTFont(io.BytesIO(next(parts[n] for n in parts if f"fonts/{family}." in n)))
    ligatures = {(first, *lig.Component) for look in font["GSUB"].table.LookupList.Lookup
                 for sub in look.SubTable for first, ligs in sub.ligatures.items() for lig in ligs}
    assert ("f", "i") in ligatures
    back = back_to_pdf(api, files, fx.typeset_pdf(files))
    glyphs, _ = traced(back[0])[fx.TYPESET_LIGATURE_WORD]
    assert glyphs.count(-1) == 1      # "fi" is one glyph read as two letters


def test_one_glyph_drawn_for_two_characters_reads_as_each(api, files):
    """A no-break space drawn with the space's glyph, a soft hyphen with
    the hyphen's: the PDF made back still reads them apart."""
    back = back_to_pdf(api, files, fx.typeset_pdf(files))
    assert fx.TYPESET_SHARED in back[0].get_text().splitlines()


def test_invisible_text_stays_invisible_and_found(api, files):
    back = back_to_pdf(api, files, fx.typeset_pdf(files))
    _, kind = traced(back[0])[fx.TYPESET_HIDDEN]
    assert kind == 3


def test_a_pdf_without_bookmarks_still_has_a_table_of_contents(api, files):
    _, data = api.roundtrip(fx.text_pdf(files), "epub")
    assert len(nav_titles(epub_parts(data))) == 1


def test_the_cover_is_the_first_page(api, files):
    from PIL import Image
    source = fitz.open(fx.typeset_pdf(files))
    _, data = api.roundtrip(fx.typeset_pdf(files), "epub")
    parts = epub_parts(data)
    href = next(i.get("href") for i in opf_of(parts).iter(f"{OPF}item") if "cover-image" in (i.get("properties") or ""))
    cover = Image.open(io.BytesIO(next(parts[n] for n in parts if n.endswith("/" + href)))).convert("L")
    first = source[0].get_pixmap(dpi=72, colorspace=fitz.csGRAY)
    small = np.asarray(cover.resize((first.width, first.height)), int)
    assert np.abs(small - np.frombuffer(first.samples, np.uint8).reshape(first.height, first.width)).mean() < 8


def test_words_come_back_the_same(api, files):
    """Copying text out of the PDF made back gives the same words."""
    source = fitz.open(fx.typeset_pdf(files))
    back = back_to_pdf(api, files, fx.typeset_pdf(files))
    for old, new in zip(source, back):
        assert [w[4] for w in new.get_text("words")] == [w[4] for w in old.get_text("words")]


def test_each_letter_s_box_is_as_wide_as_it_was(api, files):
    """A viewer highlights a selection by the letters' boxes and copies a
    space where letters stand apart: the widths come back with the fonts."""
    source = fitz.open(fx.typeset_pdf(files))
    back = back_to_pdf(api, files, fx.typeset_pdf(files))

    def widths(page):
        """(character, point) -> width, for the fonts the file carries."""
        return {(c["c"], round(c["origin"][0], 1), round(c["origin"][1], 1)): c["bbox"][2] - c["bbox"][0]
                for b in page.get_text("rawdict")["blocks"] for line in b.get("lines", [])
                for s in line["spans"] if "Helvetica" not in s["font"] for c in s["chars"] if not c["c"].isspace()}

    for old, new in zip(source, back):
        old_w, new_w = widths(old), widths(new)
        assert old_w.keys() <= new_w.keys()
        off = max(abs(new_w[k] - w) for k, w in old_w.items())
        assert off < 0.1, off


def test_a_reader_advances_each_letter_as_the_pdf_does(api, files):
    """A reader sets a glyph that has no x of its own, and highlights a
    selection, by the font's advance widths: the book's fonts carry the PDF's."""
    from fontTools.ttLib import TTFont
    source = fitz.open(fx.typeset_pdf(files))
    _, data = api.roundtrip(fx.typeset_pdf(files), "epub")
    parts = epub_parts(data)
    names = {f[3]: f[0] for f in source[0].get_fonts() if f[1] != "n/a"}
    checked = 0
    for name in ("Nimbus Roman Regular", "Nimbus Roman Bold"):
        pdf_font = fitz.Font(fontbuffer=source.extract_font(names[name])[3])
        book = next(TTFont(io.BytesIO(parts[n])) for n in parts if "/fonts/" in n
                    and TTFont(io.BytesIO(parts[n]))["name"].getDebugName(1) == name)
        cmap, em = book.getBestCmap(), book["head"].unitsPerEm
        for char in "Chapter1Office":
            if ord(char) in cmap:
                advance = book["hmtx"][cmap[ord(char)]][0] / em
                assert abs(advance - pdf_font.glyph_advance(ord(char))) < 0.002, (name, char)
                checked += 1
    assert checked > 10
