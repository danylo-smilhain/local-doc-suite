"""EPUB to PDF keeps the book's links: each on the words it was on, a
link out opening its address, a link within the book going to the text it
points to; a link to nowhere stays text."""
import fitz
import fixtures as fx
from conftest import needs_libreoffice


def converted(api, files) -> fitz.Document:
    _, data = api.roundtrip(fx.linked_epub(files), "pdf")
    return fitz.open(stream=data, filetype="pdf")


def under(page: fitz.Page, rect: fitz.Rect) -> str:
    """The letters whose middle is in rect, words split where they were."""
    text = ""
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for ch in span["chars"]:
                    if fitz.Rect(ch["bbox"]).tl + (fitz.Rect(ch["bbox"]).br - fitz.Rect(ch["bbox"]).tl) / 2 in rect:
                        text += ch["c"]
    return " ".join(text.split())


def links(doc: fitz.Document) -> list[tuple[int, dict, str]]:
    """(page, link, the words under it)."""
    return [(page.number, link, under(page, link["from"])) for page in doc for link in page.get_links()]


def where(doc: fitz.Document, text: str) -> tuple[int, fitz.Rect]:
    """Where text is last set: the target, not a contents line with the same words."""
    found = [(page.number, rect) for page in doc for rect in page.search_for(text)]
    assert found, text
    return found[-1]


@needs_libreoffice
def test_links_out_open_their_addresses_from_their_words(api, files):
    out = {link["uri"]: words for _, link, words in links(converted(api, files)) if link["kind"] == fitz.LINK_URI}
    for uri, words in (fx.LINKED_SITE, fx.LINKED_MAIL):
        assert uri in out, (uri, out)
        assert out[uri] == words, (uri, out[uri])


@needs_libreoffice
def test_links_within_the_book_go_to_the_text_they_point_to(api, files):
    doc = converted(api, files)
    inner = {words: link for _, link, words in links(doc) if link["kind"] == fitz.LINK_GOTO}
    for words, target in (("Chapter One: the start", "Chapter One: the start"),
                          ("Part two of chapter two", "Part two begins here"),
                          ("the second part", "Part two begins here"),                  # within its file
                          ("An anchor of the old kind", "An old kind of anchor names this line"),
                          ("[1]", "The note the reference points to."),               # its first line
                          ("1.", "Read the style guide first"),
                          ("The line named twice", "The first line named twice")):    # the first, as a reader
        assert words in inner, (words, sorted(inner))
        page, rect = where(doc, target)
        link = inner[words]
        assert link["page"] == page, (words, link["page"], page)
        assert rect.y0 - 30 <= link["to"].y <= rect.y1 + 2, (words, link["to"], rect)


@needs_libreoffice
def test_a_link_to_nowhere_stays_text(api, files):
    doc = converted(api, files)
    assert doc[0].search_for(fx.LINKED_NOWHERE) or any(p.search_for(fx.LINKED_NOWHERE) for p in doc)
    assert all(fx.LINKED_NOWHERE not in words for _, _, words in links(doc))
    assert all(link["page"] >= 0 for _, link, _ in links(doc) if link["kind"] == fitz.LINK_GOTO)


def test_each_target_is_one_bookmark_in_the_layout(files):
    """The DOCX the PDF is printed from names each target once: an id
    given twice is the first; a waiting bookmark goes in one paragraph."""
    from docx import Document

    # imported here, not at the top: app.config reads the storage folder when first imported
    from app.ebooks.epub import epub_to_book_docx
    out = files / "linked-layout.docx"
    epub_to_book_docx(str(fx.linked_epub(files)), str(out))
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    names = [b.get(f"{w}name") for b in Document(str(out)).element.body.iter(f"{w}bookmarkStart")]
    assert names and len(names) == len(set(names)), names
