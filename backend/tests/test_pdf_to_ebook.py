"""PDF to EPUB / PDF to FB2: a PDF book becomes an e-book that reflows,
its text in paragraphs, its chapters from the bookmarks, its cover, title
and author kept, the page furniture (running header, page numbers) gone."""
import io
import re
import zipfile
from xml.etree import ElementTree as ET

import fixtures as fx
from conftest import needs_tesseract

OPF = "{http://www.idpf.org/2007/opf}"
DC = "{http://purl.org/dc/elements/1.1/}"
FB = "{http://www.gribuser.ru/xml/fictionbook/2.0}"


def epub_parts(data: bytes) -> dict[str, bytes]:
    book = zipfile.ZipFile(io.BytesIO(data))
    assert book.read("mimetype") == b"application/epub+zip"
    return {name: book.read(name) for name in book.namelist()}


def opf_of(parts):
    name = next(n for n in parts if n.endswith(".opf"))
    return ET.fromstring(parts[name])


def body_text(parts) -> str:
    """The text of the book's chapters, tags kept (navigation and cover left out)."""
    pages = sorted(n for n in parts if re.search(r"ch\d+\.xhtml$", n))
    return "\n".join(parts[n].decode() for n in pages)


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


def test_pdf_to_epub_keeps_title_author_and_cover(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "epub")
    parts = epub_parts(data)
    opf = opf_of(parts)
    assert opf.find(f".//{DC}title").text == fx.BOOK_TITLE
    assert opf.find(f".//{DC}creator").text == fx.BOOK_AUTHOR
    covers = [i for i in opf.iter(f"{OPF}item") if "cover-image" in (i.get("properties") or "")]
    assert len(covers) == 1


def test_pdf_to_epub_chapters_come_from_the_bookmarks(api, files):
    """The cover page is the book's cover, not a chapter of its own."""
    _, data = api.roundtrip(fx.book_pdf(files), "epub")
    assert nav_titles(epub_parts(data)) == [
        (1, "Title page"), (1, "Chapter 1: Getting Started"), (2, "First steps"),
        (1, "Chapter 2: Going Further"), (2, "Next steps"), (1, "Afterword"), (1, "Appendix")]


def test_pdf_to_epub_text_flows_in_paragraphs(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "epub")
    html = body_text(epub_parts(data))
    paragraphs = [plain(p).strip() for p in re.findall(r"<p[^>]*>(.*?)</p>", html, re.DOTALL)]
    for whole in ("This paragraph runs over two lines and keeps going until the very end.",
                  "A word split at the end of a line: conversion, which a book must join again.",
                  'The last paragraph of this page goes on to a "quote" that runs onto the next page and ends here.',
                  "The second chapter has a paragraph too.",
                  "The afterword is short but its paragraph does run over a page break as well.",
                  "Left column first line left column second line.",
                  "Words set far apart.", "Further reading 117",
                  "Right column first line right column second line."):
        assert whole in paragraphs, (whole, paragraphs)


def test_pdf_to_epub_leaves_out_running_headers_and_page_numbers(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "epub")
    text = plain(body_text(epub_parts(data)))
    assert fx.BOOK_HEADER not in text and "AFTERWORD" not in text and "NOTES ON SOURCES" not in text
    assert "APPENDIX" not in text
    assert not re.search(r"(^|\s)([345]|ix|x)(\s|$)", text), text


def test_pdf_to_epub_keeps_bold_italic_and_pictures(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "epub")
    parts = epub_parts(data)
    html = body_text(parts)
    assert re.search(r"<(strong|b)>important</(strong|b)>", html)
    assert re.search(r"<(em|i)>leaning</(em|i)>", html)
    assert len(re.findall(r"<img ", html)) == 1      # the picture in chapter 1; the cover is apart


def test_pdf_to_fb2_is_a_book_with_sections_and_cover(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "fb2")
    book = ET.fromstring(data)
    info = book.find(f"{FB}description/{FB}title-info")
    assert info.find(f"{FB}book-title").text == fx.BOOK_TITLE
    author = info.find(f"{FB}author")
    assert " ".join(e.text for e in author if e.text) == fx.BOOK_AUTHOR
    assert info.find(f"{FB}coverpage") is not None
    titles = [plain(ET.tostring(t, encoding="unicode")).strip() for t in book.iter(f"{FB}title")]
    assert titles[-7:] == ["Title page", "Chapter 1: Getting Started", "First steps",
                           "Chapter 2: Going Further", "Next steps", "Afterword", "Appendix"]
    text = plain(ET.tostring(book.find(f"{FB}body"), encoding="unicode"))
    assert "A word split at the end of a line: conversion, which a book must join again." in text
    assert fx.BOOK_HEADER not in text


def paragraphs_of(data: bytes) -> list[str]:
    html = body_text(epub_parts(data))
    return [plain(p).strip() for p in re.findall(r"<p[^>]*>(.*?)</p>", html, re.DOTALL)]


def test_soft_hyphens_go_and_a_word_s_own_hyphen_stays(api, files):
    """Where the typesetter marks its breaks with soft hyphens, a hyphen at a
    line end belongs to the word."""
    _, data = api.roundtrip(fx.book_pdf(files, soft_hyphens=True), "epub")
    paragraphs = paragraphs_of(data)
    assert "A word split at the end of a line: conversion, which a book must join again." in paragraphs
    assert "A word that keeps its hyphen at a line end is well-known to typesetters." in paragraphs


def test_footnotes_follow_the_paragraph_they_interrupted(api, files):
    """Footnotes at the foot of a page come after the paragraph that runs on
    to the next page, each a paragraph of its own."""
    _, data = api.roundtrip(fx.book_pdf(files), "epub")
    paragraphs = paragraphs_of(data)
    cut = next(n for n, p in enumerate(paragraphs) if p.startswith("The last paragraph of this page"))
    assert paragraphs[cut].endswith("ends here.")
    assert paragraphs[cut + 1:cut + 3] == ["1 First note on the page.", "2 Second note on the page."]


def test_a_line_ending_in_a_hyphen_and_a_line_break_still_joins():
    """PyMuPDF may give a line's text with its line break: "in-\\n"."""
    from app.pdf_book import Line, Run, paragraphs
    lines = [Line(60, 100, 300, 113, 10.5, [Run("employing well-qualified in-\n")]),
             Line(60, 116, 300, 129, 10.5, [Run("house people.")])]
    joined = paragraphs(lines, 10.5, soft_hyphens=True)
    assert "".join(r.text for r in joined[0].runs) == "employing well-qualified in-house people."


@needs_tesseract
def test_a_scanned_page_is_read_by_ocr(api, files):
    """A page that is only a picture of text has its text recognised."""
    _, data = api.roundtrip(fx.scanned_pdf(files), "epub")
    assert fx.OCR_WORD in plain(body_text(epub_parts(data)))


def test_printed_headings_become_the_bookmark_headings_only(api, files):
    """The lines that print a chapter's title (over two lines too) are its
    heading, named as the bookmark; they are not left in the text."""
    _, data = api.roundtrip(fx.book_pdf(files), "epub")
    paragraphs = paragraphs_of(data)
    for printed in ("Chapter 1: Getting Started", "First steps", "Chapter 2", "Going Further", "Next steps"):
        assert printed not in paragraphs, printed


@needs_tesseract
def test_a_scanned_page_keeps_its_bookmark(api, files):
    import fitz
    path = fx.scanned_pdf(files)
    doc = fitz.open(path)
    doc.set_toc([[1, "Invoices", 1]])
    doc.save(str(files / "marked.pdf"))
    _, data = api.roundtrip(files / "marked.pdf", "epub")
    assert nav_titles(epub_parts(data)) == [(1, "Invoices")]
