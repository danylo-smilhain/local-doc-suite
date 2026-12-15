"""EPUB to PDF on a book whose pages' text a tool put loose in their SVG
(a translator emptied each page's drawing and set the text after it):
the text is the page's, each page its own page of the PDF."""
import fitz
import fixtures as fx


def converted(api, files) -> fitz.Document:
    _, data = api.roundtrip(fx.loose_svg_epub(files), "pdf")
    return fitz.open(stream=data, filetype="pdf")


def test_text_loose_in_a_page_s_svg_is_the_page_s_text(api, files):
    doc = converted(api, files)
    text = " ".join(" ".join(page.get_text().split()) for page in doc)
    for page in fx.LOOSE_SVG_PAGES:
        assert page in text, (page, text)
    assert fx.LOOSE_SVG_TITLE not in text


def test_each_page_of_the_book_is_a_page_of_the_pdf(api, files):
    doc = converted(api, files)
    pages = [" ".join(page.get_text().split()) for page in doc]
    found = [next(k for k, t in enumerate(pages) if want in t) for want in fx.LOOSE_SVG_PAGES]
    assert found[0] < found[1], pages
    assert any(page.get_images() for page in doc)          # the drawing's picture is still there
