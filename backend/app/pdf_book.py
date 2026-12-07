"""PDF -> EPUB / FB2: a PDF book read as a book, not as pages.

Pandoc writes the e-book; it cannot read PDF, so the PDF is read here into
plain HTML first: the text in reading order and in paragraphs, the chapters
from the bookmarks, the pictures, the title, author and cover.

Glossary
- line: a line of text as PyMuPDF reads it, with its place, size and runs.
- run: a piece of a line in one style: bold, italic, superscript.
- body size: the font size most of the book's text is set in.
- furniture: what is on a page but not in the book's text: running headers
  and footers (the same text, page numbers aside, in the top or bottom band
  of two pages or more) and page numbers.
- drop cap: a big first letter set apart from its paragraph.
- note: a paragraph in small type below the text of a page, a footnote.
- entry: a bookmark (outline item): level, title, page.
- cover page: a first page with pictures and no text; it becomes the cover.
"""
from __future__ import annotations

import html
import os
import re
import statistics
import tempfile
from collections import Counter
from dataclasses import dataclass, field

import fitz
import pypandoc

from app.ocr import (
    OCR_LANG,
    OCR_LANG_SAMPLE_PAGES,
    _ocr_png,
    _render_page_png,
    available_ocr_lang,
    ocr_lang_for,
    page_needs_ocr,
)

BAND = 0.12              # top and bottom share of a page where furniture lives
FURNITURE_PAGES = 2      # a band line repeated on this many pages is furniture
PARA_GAP = 0.5           # a gap above a line wider than this many body sizes starts a paragraph
INDENT = 0.8             # a line indented by this many sizes starts a paragraph
NOTE_SIZE = 0.85         # type this much smaller than the body is a note
SUP_SIZE = 0.75          # a run this much smaller than its line is a superscript
DROP_CAP = 2.0           # a single letter this much bigger than the body is a drop cap
MIN_PICTURE = 24         # px: smaller pictures are rules and dots
COVER_DPI = 150
BULLETS = tuple("\u2022\u25e6\u25aa\u2023\u25cf\u25a0")      # a line opening with one is a list item
SENTENCE_END = ".!?:…"         # a closing quote alone ends no sentence: “top secret” information


@dataclass(frozen=True)
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    sup: bool = False


@dataclass
class Line:
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    runs: list[Run]

    @property
    def text(self) -> str:
        return "".join(r.text for r in self.runs)


@dataclass
class Para:
    runs: list[Run]
    y0: float
    size: float
    note: bool = False


@dataclass
class Heading:
    level: int
    text: str
    y0: float = -1.0


@dataclass
class Picture:
    path: str
    y0: float


@dataclass
class Book:
    title: str
    authors: list[str]
    cover: str | None
    items: list = field(default_factory=list)


# ---- reading a page --------------------------------------------------------

def _spaces(text: str) -> str:
    return re.sub(r"[\t\n\r\u2002\u2003\u2009\u00a0 ]+", " ", text)


def _run(span: dict, line_size: float) -> Run:
    font = span["font"].lower()
    flags = span["flags"]
    return Run(_spaces(span["text"]), bold=bool(flags & 16) or "bold" in font,
               italic=bool(flags & 2) or "ital" in font or "oblique" in font,
               sup=span["size"] <= SUP_SIZE * line_size)


def _line(raw: dict) -> Line | None:
    spans = [s for s in raw["spans"] if s["text"].strip()]
    if not spans:
        return None
    size = max(s["size"] for s in spans)
    x0, y0, x1, y1 = raw["bbox"]
    return Line(x0, y0, x1, y1, size, [_run(s, size) for s in raw["spans"] if s["text"]])


def page_lines(page) -> tuple[list[Line], list[dict]]:
    """Lines of text and picture blocks of a page, in reading order."""
    lines, pictures = [], []
    for block in page.get_text("dict", sort=True, flags=fitz.TEXTFLAGS_DICT)["blocks"]:
        if block["type"] == 1:
            pictures.append(block)
            continue
        lines += [ln for ln in map(_line, block["lines"]) if ln]
    return lines, pictures


# ---- furniture ---------------------------------------------------------------

def _row(a: Line, b: Line) -> bool:
    """a and b stand on one printed row: they overlap by half a line's height."""
    return min(a.y1, b.y1) - max(a.y0, b.y0) > 0.5 * min(a.y1 - a.y0, b.y1 - b.y0)



PAGE_MARK = re.compile(r"(\d+|[ivxlcdm]+|[|•·–—-])", re.IGNORECASE)


def _furniture_key(text: str) -> str:
    """A band line without the page number and separators at its ends:
    "FOREWORD | ix" and "x | FOREWORD" are both "foreword"; "4" is ""."""
    words = text.split()
    while words and PAGE_MARK.fullmatch(words[0]):
        words.pop(0)
    while words and PAGE_MARK.fullmatch(words[-1]):
        words.pop()
    return " ".join(words).casefold()


def _in_band(line: Line, height: float) -> bool:
    return line.y1 < BAND * height or line.y0 > (1 - BAND) * height


def furniture_keys(pages: list[tuple[list[Line], float]]) -> set[str]:
    """Texts of band lines repeated on several pages, digits made alike."""
    seen = Counter()
    for lines, height in pages:
        seen.update({_furniture_key(ln.text) for ln in lines if _in_band(ln, height)})
    return {key for key, count in seen.items() if key and count >= FURNITURE_PAGES}


def _numbered(line: Line, body: float) -> bool:
    """A line in body type or smaller with a page number set off by a
    separator at an end of it: "4 | TITLE", "TITLE | ix" (a footnote's "2 Text"
    has none)."""
    marked = _furniture_key(line.text) != " ".join(line.text.split()).casefold()
    return line.size <= body + 0.5 and marked and re.search(r"[|•·]", line.text) is not None


def furniture_of(lines: list[Line], height: float, keys: set[str], body: float) -> list[Line]:
    """The page's furniture: band lines whose text is a running header or a
    page number, carries a page number, or is printed on one row with one."""
    band = [ln for ln in lines if _in_band(ln, height)]
    found = [ln for ln in band if _furniture_key(ln.text) in keys or _numbered(ln, body) or not _furniture_key(ln.text)]
    numbers = [ln for ln in found if not _furniture_key(ln.text) or _numbered(ln, body)]
    found += [ln for ln in band if ln not in found and any(_row(ln, n) for n in numbers)]
    return found


# ---- drop caps and paragraphs -------------------------------------------------

def merge_drop_caps(lines: list[Line], body: float) -> list[Line]:
    """A big single letter goes to the start of the line beside its top. The
    lines keep PyMuPDF's order, which reads each column to its end."""
    merged = []
    for cap in lines:
        if len(cap.text.strip()) != 1 or not cap.text.strip().isalpha() or cap.size < DROP_CAP * body:
            continue
        beside = [ln for ln in lines if ln is not cap and ln.x0 >= cap.x1 - 1 and cap.y0 <= ln.y0 <= cap.y1]
        if beside:
            first = min(beside, key=lambda ln: ln.y0)
            first.runs = [Run(cap.text.strip(), first.runs[0].bold, first.runs[0].italic)] + first.runs
            merged.append(cap)
    return [ln for ln in lines if not any(ln is cap for cap in merged)]


def _same_row(line: Line, prev: Line) -> bool:
    """Pieces of one printed line: spread words, a contents row's page number."""
    return line.x0 >= prev.x1 - 1 and _row(line, prev)


def _starts_note(line: Line) -> bool:
    """A line opening with a raised number or mark: a footnote of its own."""
    first = line.runs[0]
    return first.sup and re.fullmatch(r"\s*(\d+|[*†‡§])\s*", first.text) is not None


def _starts_paragraph(line: Line, prev: Line, body: float) -> bool:
    if _same_row(line, prev):
        return False
    return (_starts_note(line) or line.text.lstrip().startswith(BULLETS)
            or line.y0 - prev.y1 > PARA_GAP * body
            or line.x0 > prev.x0 + INDENT * line.size)


def _joined(runs: list[Run], line: Line, soft_hyphens: bool) -> list[Run]:
    """runs with line appended: a word broken over the line end is mended."""
    last = runs[-1].text.rstrip()
    first = line.text.lstrip()
    if last.endswith("\u00ad"):      # dropped when written (_run_html)
        cut, glue = 0, ""
    elif last.endswith("-") and first[:1].islower():
        cut, glue = (0, "") if soft_hyphens else (1, "")
    else:
        cut, glue = 0, " "
    runs = runs[:-1] + [Run(last[:len(last) - cut] + glue, runs[-1].bold, runs[-1].italic, runs[-1].sup)]
    head = Run(line.runs[0].text.lstrip(), line.runs[0].bold, line.runs[0].italic, line.runs[0].sup)
    return runs + [head] + line.runs[1:]


def paragraphs(lines: list[Line], body: float, soft_hyphens: bool) -> list[Para]:
    found: list[Para] = []
    prev = None
    for line in lines:
        if prev is None or _starts_paragraph(line, prev, body):
            found.append(Para(list(line.runs), line.y0, line.size))
        else:
            found[-1].runs = _joined(found[-1].runs, line, soft_hyphens)
        prev = line
    last_body = max((p.y0 for p in found if p.size > NOTE_SIZE * body), default=-1)
    for p in found:
        p.note = p.size <= NOTE_SIZE * body and p.y0 > last_body
    return found


# ---- headings from bookmarks ----------------------------------------------------

def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def match_heading(lines: list[Line], title: str) -> tuple[int, int] | None:
    """[start, end) of the lines that spell the beginning of title, if any."""
    want = _letters(title)
    for start, line in enumerate(lines):
        got = _letters(line.text)
        if not got or not want.startswith(got):
            continue
        end = start + 1
        while end < len(lines) and _letters(lines[end].text) and want.startswith(got + _letters(lines[end].text)):
            got += _letters(lines[end].text)
            end += 1
        if len(got) >= 0.6 * len(want):
            return start, end
    return None


def headings_of(lines: list[Line], entries: list[tuple[int, str]]) -> tuple[list[Heading], list[Line]]:
    """The page's bookmarks as headings, at the lines that print them (those
    lines leave the text) or at the top of the page."""
    found, rest = [], list(lines)
    for level, title in entries:
        span = match_heading(rest, title)
        y0 = -1.0
        if span:
            y0 = rest[span[0]].y0
            del rest[span[0]:span[1]]
        found.append(Heading(min(level, 3), title.strip(), y0))
    return found, rest


# ---- the book ----------------------------------------------------------------

def _authors(raw: str) -> list[str]:
    """"Singleton, Alex(Author); Bo Li" -> ["Alex Singleton", "Bo Li"]."""
    names = []
    for name in re.split(r"[;&]", re.sub(r"\([^)]*\)", "", raw or "")):
        name = name.strip()
        if name.count(",") == 1:
            last, first = (part.strip() for part in name.split(","))
            name = f"{first} {last}"
        if name:
            names.append(name)
    return names


def _is_cover(page) -> bool:
    return not page.get_text().strip() and bool(page.get_images())


def _save_picture(block: dict, folder: str, n: int) -> str | None:
    if min(block["width"], block["height"]) < MIN_PICTURE:
        return None
    path = os.path.join(folder, f"picture{n}.{block['ext']}")
    with open(path, "wb") as f:
        f.write(block["image"])
    return path


def _ocr_lang(doc, pages: list[int]) -> str:
    """The language order for the book's scanned pages, chosen once from a
    few of them (app.ocr.ocr_lang_for)."""
    if not pages:
        return OCR_LANG
    lang = available_ocr_lang(OCR_LANG)
    return ocr_lang_for([_render_page_png(doc[n]) for n in pages[:OCR_LANG_SAMPLE_PAGES]], lang)


def _ocr_items(page, body: float, lang: str) -> list[Para]:
    """A page that is only a picture of text: its OCR text, a paragraph a block."""
    text = _ocr_png(_render_page_png(page), lang)
    chunks = [re.sub(r"\s*\n\s*", " ", c).strip() for c in re.split(r"\n\s*\n", text)]
    return [Para([Run(c)], n, body) for n, c in enumerate(chunks) if c]


def _page_items(page, lines, entries, ctx) -> list:
    height = page.rect.height
    furniture = furniture_of(lines, height, ctx["keys"], ctx["body"])
    text = [ln for ln in lines if not any(ln is f for f in furniture)]
    text = merge_drop_caps(text, ctx["body"])
    heads, text = headings_of(text, entries)
    items = heads + paragraphs(text, ctx["body"], ctx["soft"])
    for block in ctx["pictures"]:
        path = _save_picture(block, ctx["folder"], ctx["count"])
        if path:
            ctx["count"] += 1
            items.append(Picture(path, block["bbox"][1]))
    return sorted(items, key=lambda item: item.y0)


def _continues(prev, item) -> bool:
    """A paragraph cut by the page end goes on at the top of the next page."""
    if not (isinstance(prev, Para) and isinstance(item, Para)) or prev.note or item.note:
        return False
    last, first = "".join(r.text for r in prev.runs).rstrip(), "".join(r.text for r in item.runs).lstrip()
    return bool(last) and bool(first) and last[-1] not in SENTENCE_END and (first[0].islower() or last[-1] in "-\u00ad")


def _add_page(items: list, page_items: list, notes: list, soft: bool) -> None:
    """Page items onto the book's; notes wait until a cut paragraph is whole."""
    body = [i for i in page_items if not (isinstance(i, Para) and i.note)]
    if body and items and _continues(items[-1], body[0]):
        items[-1].runs = _joined(items[-1].runs, Line(0, 0, 0, 0, body[0].size, body[0].runs), soft)
        body = body[1:]
    items += notes + body
    notes[:] = [i for i in page_items if isinstance(i, Para) and i.note]


def read_book(path: str, folder: str) -> Book:
    doc = fitz.open(path)
    try:
        start = 1 if len(doc) > 1 and _is_cover(doc[0]) else 0
        read = [page_lines(page) for page in doc]
        sizes = [ln.size for lines, _ in read[start:] for ln in lines for _ in ln.text]
        ctx = {"body": statistics.median(sizes) if sizes else 11.0, "folder": folder, "count": 1,
               "soft": any(ln.text.rstrip().endswith("\u00ad") for lines, _ in read for ln in lines),
               "keys": furniture_keys([(read[n][0], doc[n].rect.height) for n in range(start, len(doc))])}
        entries: dict[int, list] = {}
        for level, title, page in doc.get_toc():
            if page - 1 >= start:
                entries.setdefault(page - 1, []).append((level, title))
        cover = os.path.join(folder, "cover.png")
        doc[0].get_pixmap(dpi=COVER_DPI).save(cover)
        book = Book(_title(doc, read, start), _authors(doc.metadata.get("author", "")), cover)
        notes: list = []
        scanned = [n for n in range(start, len(doc)) if page_needs_ocr(doc[n]) and not read[n][0]]
        lang = _ocr_lang(doc, scanned)
        for n in range(start, len(doc)):
            lines, ctx["pictures"] = read[n]
            if n in scanned:      # its bookmarks open the page
                page_items = [Heading(min(level, 3), title.strip()) for level, title in entries.get(n, [])]
                page_items += _ocr_items(doc[n], ctx["body"], lang)
            else:
                page_items = _page_items(doc[n], lines, entries.get(n, []), ctx)
            _add_page(book.items, page_items, notes, ctx["soft"])
        book.items += notes
        return book
    finally:
        doc.close()


def _title(doc, read, start) -> str:
    """The metadata's title, else the biggest line of the first text page."""
    title = (doc.metadata.get("title") or "").strip()
    if title:
        return title
    for lines, _ in read[start:]:
        if lines:
            return max(lines, key=lambda ln: ln.size).text.strip()
    return "Untitled"


# ---- writing ---------------------------------------------------------------------

def _run_html(run: Run) -> str:
    text = html.escape(run.text.replace("\u00ad", ""))
    if run.sup:
        text = f"<sup>{text}</sup>"
    if run.italic:
        text = f"<em>{text}</em>"
    if run.bold:
        text = f"<strong>{text}</strong>"
    return text


def _merged(runs: list[Run]) -> list[Run]:
    out: list[Run] = []
    for run in runs:
        if out and (out[-1].bold, out[-1].italic, out[-1].sup) == (run.bold, run.italic, run.sup):
            out[-1] = Run(out[-1].text + run.text, run.bold, run.italic, run.sup)
        else:
            out.append(run)
    return out


def book_html(book: Book) -> str:
    parts = []
    for item in book.items:
        if isinstance(item, Heading):
            parts.append(f"<h{item.level}>{html.escape(item.text)}</h{item.level}>")
        elif isinstance(item, Picture):
            parts.append(f'<p><img src="{html.escape(item.path)}" alt="" /></p>')
        else:
            body = "".join(map(_run_html, _merged(item.runs))).strip()
            if body:
                parts.append(f'<p class="note">{body}</p>' if item.note else f"<p>{body}</p>")
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"/><title>"
            f"{html.escape(book.title)}</title></head><body>\n" + "\n".join(parts) + "\n</body></html>")


def _split_arg() -> str:
    major = int(pypandoc.get_pandoc_version().split(".")[0])
    return "--split-level=1" if major >= 3 else "--epub-chapter-level=1"


def pdf_to_ebook(in_path: str, out_path: str, fmt: str) -> None:
    """fmt: "epub" or "fb2"."""
    with tempfile.TemporaryDirectory() as folder:
        book = read_book(in_path, folder)
        source = os.path.join(folder, "book.html")
        with open(source, "w", encoding="utf-8") as f:
            f.write(book_html(book))
        args = ["-M", f"title={book.title}"] + [arg for a in book.authors for arg in ("-M", f"author={a}")]
        if fmt == "epub":
            args += [_split_arg(), "--toc-depth=2", f"--epub-cover-image={book.cover}"]
        else:
            args += ["-M", f"cover-image={book.cover}"]
        pypandoc.convert_file(source, "epub3" if fmt == "epub" else "fb2", format="html",
                              outputfile=out_path, extra_args=args)
