"""PDF to FB2: a PDF book becomes an e-book that reflows, its text in
paragraphs, its chapters from the bookmarks, its cover, title and author
kept, the page furniture (running header, page numbers) gone. (PDF to EPUB
keeps the pages as they are: test_pdf_to_fixed_epub.py.)"""
import re
from xml.etree import ElementTree as ET

import fixtures as fx
from conftest import needs_tesseract

FB = "{http://www.gribuser.ru/xml/fictionbook/2.0}"


def plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def fb2_of(data: bytes):
    return ET.fromstring(data)


def body_xml(data: bytes) -> str:
    """The book's body, tags kept (the description, with its cover, left out)."""
    return ET.tostring(fb2_of(data).find(f"{FB}body"), encoding="unicode").replace("ns0:", "")


def paragraphs_of(data: bytes) -> list[str]:
    """The text paragraphs (a title's lines are <p> too: left out)."""
    body = fb2_of(data).find(f"{FB}body")
    in_titles = {id(p) for t in body.iter(f"{FB}title") for p in t.iter(f"{FB}p")}
    return [plain(ET.tostring(p, encoding="unicode")).strip()
            for p in body.iter(f"{FB}p") if id(p) not in in_titles]


def section_titles(data: bytes) -> list[str]:
    return [plain(ET.tostring(t, encoding="unicode")).strip() for t in fb2_of(data).iter(f"{FB}title")]


def test_pdf_to_fb2_text_flows_in_paragraphs(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "fb2")
    paragraphs = paragraphs_of(data)
    for whole in ("This paragraph runs over two lines and keeps going until the very end.",
                  "A word split at the end of a line: conversion, which a book must join again.",
                  'The last paragraph of this page goes on to a "quote" that runs onto the next page and ends here.',
                  "The second chapter has a paragraph too.",
                  "The afterword is short but its paragraph does run over a page break as well.",
                  "Left column first line left column second line.",
                  "Words set far apart.", "Further reading 117",
                  "Right column first line right column second line."):
        assert whole in paragraphs, (whole, paragraphs)


def test_each_item_of_a_list_is_a_paragraph_of_its_own(api, files):
    """A list after a footnote, its items set in two columns: one item, one
    paragraph, the two columns of a row together."""
    _, data = api.roundtrip(fx.book_pdf(files), "fb2")
    paragraphs = paragraphs_of(data)
    assert "\u2022 United Kingdom and Ireland www.abc.org.uk" in paragraphs, paragraphs
    assert "\u2022 United States www.auditedmedia.com" in paragraphs


def test_pdf_to_fb2_leaves_out_running_headers_and_page_numbers(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "fb2")
    text = " ".join(paragraphs_of(data))
    assert fx.BOOK_HEADER not in text and "AFTERWORD" not in text and "NOTES ON SOURCES" not in text
    assert "APPENDIX" not in text
    assert not re.search(r"(^|\s)([345]|ix|x)(\s|$)", text), text


def test_pdf_to_fb2_keeps_bold_italic_and_pictures(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "fb2")
    body = body_xml(data)
    assert re.search(r"<strong>important</strong>", body)
    assert re.search(r"<emphasis>leaning</emphasis>", body)
    assert len(re.findall(r"<image ", body)) == 1      # the picture in chapter 1; the cover is apart


def test_pdf_to_fb2_is_a_book_with_sections_and_cover(api, files):
    _, data = api.roundtrip(fx.book_pdf(files), "fb2")
    book = ET.fromstring(data)
    info = book.find(f"{FB}description/{FB}title-info")
    assert info.find(f"{FB}book-title").text == fx.BOOK_TITLE
    author = info.find(f"{FB}author")
    assert " ".join(e.text for e in author if e.text) == fx.BOOK_AUTHOR
    assert info.find(f"{FB}coverpage") is not None
    titles = section_titles(data)
    assert titles[-7:] == ["Title page", "Chapter 1: Getting Started", "First steps",
                           "Chapter 2: Going Further", "Next steps", "Afterword", "Appendix"]
    text = plain(ET.tostring(book.find(f"{FB}body"), encoding="unicode"))
    assert "A word split at the end of a line: conversion, which a book must join again." in text
    assert fx.BOOK_HEADER not in text


def test_soft_hyphens_go_and_a_word_s_own_hyphen_stays(api, files):
    """Where the typesetter marks its breaks with soft hyphens, a hyphen at a
    line end belongs to the word."""
    _, data = api.roundtrip(fx.book_pdf(files, soft_hyphens=True), "fb2")
    paragraphs = paragraphs_of(data)
    assert "A word split at the end of a line: conversion, which a book must join again." in paragraphs
    assert "A word that keeps its hyphen at a line end is well-known to typesetters." in paragraphs


def test_footnotes_follow_the_paragraph_they_interrupted(api, files):
    """Footnotes at the foot of a page come after the paragraph that runs on
    to the next page, each a paragraph of its own."""
    _, data = api.roundtrip(fx.book_pdf(files), "fb2")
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


def _has_ocr_lang(lang: str) -> bool:
    try:
        import pytesseract
        return lang in pytesseract.get_languages(config="")
    except Exception:
        return False


@needs_tesseract
def test_a_scanned_page_is_read_by_ocr(api, files):
    """A page that is only a picture of text has its text recognised; a
    short English word comes out in Latin letters even with Ukrainian
    installed and tried first (not "ІММОІСЕ")."""
    _, data = api.roundtrip(fx.scanned_pdf(files), "fb2")
    assert fx.OCR_WORD in " ".join(paragraphs_of(data))


@needs_tesseract
def test_a_scanned_ukrainian_word_stays_cyrillic(api, files):
    """The other way round: a short Ukrainian word is not read as Latin."""
    import pytest
    if not _has_ocr_lang("ukr"):
        pytest.skip("Tesseract has no Ukrainian")
    _, data = api.roundtrip(fx.scanned_pdf(files, word="РАХУНОК"), "fb2")
    assert "РАХУНОК" in " ".join(paragraphs_of(data))


def test_printed_headings_become_the_bookmark_headings_only(api, files):
    """The lines that print a chapter's title (over two lines too) are its
    heading, named as the bookmark; they are not left in the text."""
    _, data = api.roundtrip(fx.book_pdf(files), "fb2")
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
    _, data = api.roundtrip(files / "marked.pdf", "fb2")
    assert section_titles(data)[-1:] == ["Invoices"]
