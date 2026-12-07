"""PDF -> fixed-layout EPUB, and such an EPUB back to PDF, page for page.

Glossary
- page: one page of the PDF; in the EPUB one XHTML document whose viewport
  is the page's size in points and whose body is one SVG of that size.
- art: everything a page draws but its text (pictures, rules, shapes), as
  MuPDF writes it to SVG.
- glyph: one character of text at its own point (x, baseline y).
- run: glyphs of one font, matrix and colour: one SVG <text>, an x for
  each glyph, so every letter stands where the PDF put it.
- matrix: (a, b, c, d), what a glyph's em square becomes on the page (y
  down): (s, 0, 0, -s) for type of size s; it also says rotated, slanted
  or stretched (a header's bar set 7 wide and 11.76 high).
- book font: a font the PDF carries, made into an OpenType file the EPUB
  holds and the PDF made back from it embeds again. A font the PDF does not
  carry is named by its family (serif, sans-serif, monospace).

The page format lives here alone: page_xhtml writes it, read_page reads it.
"""
from __future__ import annotations

import base64
import html
import io
import math
import posixpath
import re
import struct
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

import fitz
from fontTools.cffLib import CFFFontSet
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.misc.psCharStrings import T2WidthExtractor
from fontTools.ttLib import TTFont, TTLibError, newTable
from pymupdf import mupdf

from app.pdf_book import _authors

SVG = "http://www.w3.org/2000/svg"
XHTML = "http://www.w3.org/1999/xhtml"
OPF_NS = "http://www.idpf.org/2007/opf"
PUA = 0xE000              # glyphs no character names get codes from here
COVER_DPI = 150


# ---------------------------------------------------------------- data

@dataclass
class Glyph:
    char: str
    x: float
    y: float


@dataclass
class Run:
    font: str             # a book font's family, or a generic family
    matrix: tuple[float, float, float, float]
    color: str            # "#rrggbb"
    glyphs: list[Glyph]
    hidden: bool = False  # invisible text (a scan's recognised layer)

    @property
    def size(self) -> float:
        a, b, c, d = self.matrix
        return math.hypot(a, b) or math.hypot(c, d) or 1.0

    @property
    def shape(self) -> tuple[float, float, float, float]:
        """The matrix with the size taken out: (1, 0, 0, 1) for upright type."""
        a, b, c, d = self.matrix
        s = self.size
        return (a / s, b / s, -c / s, -d / s)

    def advance(self, width: float) -> tuple[float, float]:
        """Where a glyph width em wide moves the next one."""
        a, b, _c, _d = self.matrix
        return width * a, width * b


@dataclass
class BookFont:
    family: str           # f1, f2, ... in the EPUB
    name: str             # the PDF's name, subset prefix dropped
    data: bytes           # the OpenType file
    ext: str              # otf or ttf


@dataclass
class Page:
    width: float
    height: float
    art: str              # an SVG document, no text in it
    runs: list[Run] = field(default_factory=list)


# ---------------------------------------------------------------- fonts

def _key(name: str) -> str:
    """A font's name as both get_fonts and the text trace give it."""
    return re.sub(r"[^a-z0-9]", "", name.split("+")[-1].lower())


def _generic(name: str) -> str:
    n = name.lower()
    if any(w in n for w in ("courier", "mono", "consol")):
        return "monospace"
    if any(w in n for w in ("times", "roman", "serif", "palatino", "georgia", "garamond", "minion", "book")) \
            and "sans" not in n:
        return "serif"
    return "sans-serif"


def _names(name: str) -> dict[str, str]:
    """The PDF's own name, kept whole: a PDF made from the book names the
    font family and style together, and the style is left empty."""
    return {"familyName": name, "styleName": "", "fullName": name, "psName": re.sub(r"[^!-~]", "", name)[:63]}


def _cff_widths(top) -> dict[str, int]:
    widths = {}
    for name in top.charset:
        chars, _ = top.CharStrings.getItemAndSelector(name)
        private = chars.private
        ext = T2WidthExtractor(getattr(private, "Subrs", None) or [], chars.globalSubrs,
                               private.nominalWidthX, private.defaultWidthX)
        ext.execute(chars)
        widths[name] = round(ext.width)
    return widths


FEA_NAME = re.compile(r"[A-Za-z_.][A-Za-z0-9_.]*$")


def _with_ligatures(data: bytes, ligatures: dict[int, list[int]]) -> bytes:
    """data with a liga feature: letters -> ligature glyph (longest first)."""
    if not ligatures:
        return data
    font = TTFont(io.BytesIO(data))
    order = font.getGlyphOrder()
    rules = []
    for lig, letters in sorted(ligatures.items(), key=lambda item: -len(item[1])):
        names = [order[g] for g in letters] + [order[lig]]
        if all(FEA_NAME.match(n) for n in names):
            rules.append(f"  sub {' '.join(names[:-1])} by {names[-1]};")
    if not rules:
        return data
    addOpenTypeFeaturesFromString(font, "languagesystem DFLT dflt;\nfeature liga {\n" + "\n".join(rules) + "\n} liga;\n")
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def font_ligatures(data: bytes) -> dict[tuple[int, ...], int]:
    """The ligatures a font's liga/GSUB makes: letters' gids -> ligature gid."""
    try:
        font = TTFont(io.BytesIO(data), lazy=True)
        if "GSUB" not in font:
            return {}
        found = {}
        for lookup in font["GSUB"].table.LookupList.Lookup:
            for sub in lookup.SubTable:
                sub = getattr(sub, "ExtSubTable", sub)
                for first, ligs in getattr(sub, "ligatures", {}).items():
                    for lig in ligs:
                        letters = (first, *lig.Component)
                        found[tuple(font.getGlyphID(n) for n in letters)] = font.getGlyphID(lig.LigGlyph)
        return found
    except (TTLibError, struct.error, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return {}


def _cff_font(cff: bytes, cmap: dict[int, int], name: str) -> bytes:
    fonts = CFFFontSet()
    fonts.decompile(io.BytesIO(cff), None)
    top = fonts[fonts.fontNames[0]]
    order = list(top.charset)
    widths = _cff_widths(top)
    builder = FontBuilder(1000, isTTF=False)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap({u: order[g] for u, g in cmap.items() if g < len(order)})
    builder.setupHorizontalMetrics({g: (widths[g], 0) for g in order})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable(_names(name))
    builder.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=1000, usWinDescent=300)
    builder.setupPost()
    builder.font["CFF "] = newTable("CFF ")
    builder.font["CFF "].cff = fonts
    builder.setupMaxp()
    builder.font.sfntVersion = "OTTO"
    out = io.BytesIO()
    builder.font.save(out)
    return out.getvalue()


def _truetype_font(data: bytes, cmap: dict[int, int], name: str) -> bytes:
    font = TTFont(io.BytesIO(data))
    order = font.getGlyphOrder()
    builder = FontBuilder(font=font)
    builder.setupCharacterMap({u: order[g] for u, g in cmap.items() if g < len(order)})
    builder.setupNameTable(_names(name))
    if "OS/2" not in font:
        builder.setupOS2()
    if "post" not in font:
        builder.setupPost()
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def _sfnt(ext: str, data: bytes, cmap: dict[int, int], ligatures: dict[int, list[int]],
          name: str) -> tuple[bytes, str] | None:
    """The PDF's font program as an OpenType file whose cmap is cmap and
    whose liga feature makes each ligature of its letters."""
    try:
        if ext in ("cff", "cid"):
            font, kind = _cff_font(data, cmap, name), "otf"
        elif ext in ("ttf", "otf"):
            font, kind = _truetype_font(data, cmap, name), "otf" if data[:4] == b"OTTO" else "ttf"
        else:
            return None
        return _with_ligatures(font, ligatures), kind
    except (TTLibError, struct.error, ValueError, KeyError, IndexError, TypeError, AssertionError):
        # a font program fontTools cannot read: its family stands in
        return None
    return None


def _aliases(doc: fitz.Document, xref: int) -> set[str]:
    """Every name a PDF font goes by: its BaseFont, its descendant's, its
    descriptor's FontName (the name its program gives itself)."""
    names = set()
    objects = [xref]
    kind, value = doc.xref_get_key(xref, "DescendantFonts")
    if kind == "array":
        objects += [int(n) for n in re.findall(r"(\d+)\s+0\s+R", value)]
    elif kind == "xref":
        objects += [int(n) for n in re.findall(r"(\d+)\s+0\s+R", doc.xref_object(int(value.split()[0])))]
    for obj in list(objects):
        kind, value = doc.xref_get_key(obj, "FontDescriptor")
        if kind == "xref":
            objects.append(int(value.split()[0]))
    for obj in objects:
        for key in ("BaseFont", "FontName"):
            kind, value = doc.xref_get_key(obj, key)
            if kind == "name":
                names.add(_key(value.lstrip("/")))
    return names


class Fonts:
    """The book fonts of one PDF, and which code each glyph is written as."""

    def __init__(self, doc: fitz.Document):
        self.programs: dict[str, tuple[int, str, str]] = {}      # key -> (xref, ext, name)
        self.aliases: dict[str, str] = {}                        # any name the font goes by -> key
        for page in doc:
            for xref, ext, _type, base, *_ in page.get_fonts():
                if ext in ("cff", "cid", "ttf", "otf") and _key(base) not in self.programs:
                    self.programs[_key(base)] = (xref, ext, base.split("+")[-1])
                    for alias in _aliases(doc, xref):
                        self.aliases.setdefault(alias, _key(base))
        self.cmaps: dict[str, dict[int, int]] = {}       # key -> unicode -> gid (codes may share a glyph)
        self.private: dict[tuple[str, int], int] = {}    # (key, gid) -> a private code, for a glyph no character names
        self.ligatures: dict[str, dict[int, tuple[int, ...]]] = {}      # key -> ligature gid -> its letters
        self._spare: dict[str, int] = {}
        spans = [(self.key(s["font"]), s) for page in doc for s in page.get_texttrace()]
        spans = [(key, s) for key, s in spans if key in self.programs]
        for key, span in spans:                          # single glyphs name their characters
            for codes, gid, _ in clusters(span):
                if len(codes) == 1 and gid >= 0:
                    self._name(key, codes[0], gid)
        for key, span in spans:                          # a ligature: made of its letters, or private
            for codes, gid, _ in clusters(span):
                if len(codes) > 1 and gid >= 0:
                    if self.spelled(key, codes):
                        self.ligatures.setdefault(key, {}).setdefault(gid, tuple(codes))
                    else:
                        self._private(key, gid)
        self.book: dict[str, BookFont] = {}
        for n, (key, (xref, ext, name)) in enumerate(self.programs.items(), start=1):
            _, ext2, _, data = doc.extract_font(xref)
            ligatures = {gid: [self.cmaps[key][c] for c in codes] for gid, codes in self.ligatures.get(key, {}).items()}
            made = _sfnt(ext2, data, self.cmaps.get(key, {}), ligatures, name) if data else None
            if made:
                self.book[key] = BookFont(f"f{n}", name, made[0], made[1])

    def _name(self, key: str, code: int, gid: int) -> None:
        cmap = self.cmaps.setdefault(key, {})
        if code >= 32 and code != 0xFFFD and cmap.get(code, gid) == gid:
            cmap[code] = gid
        else:
            self._private(key, gid)

    def _private(self, key: str, gid: int) -> None:
        if (key, gid) in self.private:
            return
        cmap = self.cmaps.setdefault(key, {})
        code = self._spare.get(key, PUA)
        while code in cmap:
            code += 1
        self._spare[key] = code + 1
        cmap[code] = gid
        self.private[(key, gid)] = code

    def code(self, key: str, code: int, gid: int) -> int:
        """The code a glyph is written as: its character, if that names it."""
        return code if self.cmaps.get(key, {}).get(code) == gid else self.private[(key, gid)]

    def key(self, name: str) -> str:
        """A traced span's font as get_fonts names it. The trace names the
        font as its program does (DejaVuSans for "DejaVu Sans Book")."""
        key = _key(name)
        return key if key in self.programs else self.aliases.get(key, key)

    def spelled(self, key: str, codes: list[int]) -> bool:
        """The font has a glyph of its own for each letter of the ligature."""
        return all(c in self.cmaps.get(key, {}) for c in codes)

    def family(self, name: str) -> str:
        found = self.book.get(self.key(name))
        return found.family if found else _generic(name)


# ---------------------------------------------------------------- reading the PDF

def _color(span) -> str:
    c = span.get("color") or (0,)
    if len(c) == 1:
        r = g = b = c[0]
    elif len(c) == 4:
        k = c[3]
        r, g, b = ((1 - c[i]) * (1 - k) for i in range(3))
    else:
        r, g, b = c[:3]
    return "#" + "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in (r, g, b))


def clusters(span) -> list[tuple[list[int], int, list[tuple[float, float]]]]:
    """(characters, glyph, their points) of a traced span: a ligature is one
    glyph followed by characters of glyph -1."""
    found = []
    for code, gid, origin, _bbox in span["chars"]:
        if code in (0xFEFF, 0x200B):
            continue
        if gid < 0 and found:
            found[-1][0].append(code)
            found[-1][2].append(origin)
        else:
            found.append(([code], gid, [origin]))
    return found


def _glyphs(span, fonts: Fonts) -> list[Glyph]:
    """A traced span as glyphs. A ligature made of its letters is its first
    letter at the ligature's point and the others with no x: the font's
    liga feature puts them together again."""
    key = fonts.key(span["font"])
    glyphs = []
    for codes, gid, points in clusters(span):
        if key not in fonts.book or gid < 0:
            glyphs += [Glyph(chr(c), *pt) for c, pt in zip(codes, points) if c >= 32]
        elif len(codes) > 1 and gid in fonts.ligatures.get(key, {}):
            glyphs.append(Glyph(chr(codes[0]), *points[0]))
            glyphs += [Glyph(chr(c), math.nan, points[0][1]) for c in codes[1:]]
        else:
            glyphs.append(Glyph(chr(fonts.code(key, codes[0], gid)), *points[0]))
    return glyphs


class _Matrices(mupdf.FzDevice2):
    """The matrix of every text span a page draws, in the order the text
    trace gives them (the trace keeps a span's size and direction only)."""

    def __init__(self):
        super().__init__()
        for name in ("fill_text", "stroke_text", "clip_text", "clip_stroke_text", "ignore_text"):
            getattr(self, f"use_virtual_{name}")()
        self.spans: list[tuple[tuple[float, float, float, float], int]] = []

    def _take(self, text, ctm) -> None:
        span = text.head
        while span:
            t = span.trm
            self.spans.append(((t.a * ctm.a + t.b * ctm.c, t.a * ctm.b + t.b * ctm.d,
                                t.c * ctm.a + t.d * ctm.c, t.c * ctm.b + t.d * ctm.d), span.len))
            span = span.next

    def fill_text(self, ctx, text, ctm, *rest):
        self._take(text, ctm)

    def stroke_text(self, ctx, text, stroke, ctm, *rest):
        self._take(text, ctm)

    def clip_text(self, ctx, text, ctm, scissor):
        self._take(text, ctm)

    def clip_stroke_text(self, ctx, text, stroke, ctm, scissor):
        self._take(text, ctm)

    def ignore_text(self, ctx, text, ctm):
        self._take(text, ctm)


def _matrices(page: fitz.Page, trace: list[dict]) -> list[tuple[float, float, float, float]]:
    device = _Matrices()
    mupdf.fz_run_page(page.this, device, mupdf.FzMatrix(), mupdf.FzCookie())
    if len(device.spans) == len(trace) and all(n == len(t["chars"]) for (_, n), t in zip(device.spans, trace)):
        return [m for m, _ in device.spans]
    found = []      # the two disagree: size and direction, upright
    for span in trace:
        (dx, dy), s = span["dir"], span["size"]
        found.append((s * dx, s * dy, s * dy, -s * dx))
    return found


def _runs(page: fitz.Page, fonts: Fonts) -> list[Run]:
    runs = []
    trace = page.get_texttrace()
    for span, matrix in zip(trace, _matrices(page, trace)):
        glyphs = _glyphs(span, fonts)
        if glyphs:
            runs.append(Run(fonts.family(span["font"]), matrix, _color(span), glyphs,
                            hidden=span["type"] == 3 or span.get("opacity", 1) == 0))
    return runs


TEXT_ELEMENT = re.compile(r"<text\b.*?</text>", re.DOTALL)


def _profile(doc: fitz.Document, xref: int) -> bytes | None:
    """The ICC profile a PDF image's colour space names, if any."""
    kind, value = doc.xref_get_key(xref, "ColorSpace")
    if kind == "xref":
        value = doc.xref_object(int(value.split()[0]), compressed=True)
    m = re.search(r"/ICCBased\s+(\d+)\s+0\s+R", value or "")
    return doc.xref_stream(int(m.group(1))) if m else None


def _with_profile(jpeg: bytes, profile: bytes) -> bytes:
    """jpeg with profile in its APP2 segments, as a reader looks for it."""
    if jpeg[:2] != b"\xff\xd8" or b"ICC_PROFILE\0" in jpeg[:65536]:
        return jpeg
    size = 65519
    chunks = [profile[i:i + size] for i in range(0, len(profile), size)]
    segments = b"".join(b"\xff\xe2" + struct.pack(">H", 2 + 14 + len(c)) + b"ICC_PROFILE\0" + bytes([n, len(chunks)]) + c
                        for n, c in enumerate(chunks, start=1))
    return jpeg[:2] + segments + jpeg[2:]


def _art(page: fitz.Page) -> str:
    """The page drawn but its text. A picture whose colour profile the PDF
    keeps beside it (not in the JPEG) gets it put in, or a reader would
    take its colours for sRGB."""
    svg = page.get_svg_image(text_as_path=False)
    svg = re.sub(r"<\?xml[^>]*>\s*", "", svg)
    svg = TEXT_ELEMENT.sub("", svg)
    profiles = {}
    for img in page.get_images(full=True):
        profile = _profile(page.parent, img[0])
        if profile and img[8] == "DCTDecode":
            profiles[page.parent.xref_stream_raw(img[0])] = profile

    def give(m: re.Match) -> str:
        jpeg = base64.b64decode(re.sub(r"\s", "", m.group(1)))
        if jpeg in profiles:
            jpeg = _with_profile(jpeg, profiles[jpeg])
        return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()

    return re.sub(r"data:image/jpeg;base64,([A-Za-z0-9+/=\s]+)", give, svg) if profiles else svg


def read_pdf(doc: fitz.Document) -> tuple[list[Page], Fonts]:
    fonts = Fonts(doc)
    pages = [Page(p.rect.width, p.rect.height, _art(p), _runs(p, fonts)) for p in doc]
    return pages, fonts


# ---------------------------------------------------------------- writing the EPUB

def _num(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".")


def _pieces(glyphs: list[Glyph]) -> list[list[Glyph]]:
    """Glyphs cut so that those with no x of their own end a piece: SVG
    gives the first glyphs of a piece their x, the rest follow."""
    pieces: list[list[Glyph]] = []
    for glyph in glyphs:
        if pieces and (math.isnan(glyph.x) or not math.isnan(pieces[-1][-1].x)):
            pieces[-1].append(glyph)
        else:
            pieces.append([glyph])
    return pieces


def _place(glyphs: list[Glyph], shape: tuple[float, float, float, float] | None) -> str:
    """x (and y) of the glyphs that have one; with a shape, in the
    coordinates the <text>'s transform maps back onto the page."""
    placed = [g for g in glyphs if not math.isnan(g.x)]
    if shape is None:
        return f'x="{" ".join(_num(g.x) for g in placed)}"'
    a, b, c, d = shape
    det = a * d - b * c
    inv = [((g.x * d - g.y * c) / det, (g.y * a - g.x * b) / det) for g in placed]
    return f'x="{" ".join(_num(x) for x, _ in inv)}" y="{" ".join(_num(y) for _, y in inv)}"'


def _run_svg(run: Run) -> str:
    shape = run.shape
    upright = all(abs(v - w) < 1e-4 for v, w in zip(shape, (1, 0, 0, 1)))
    attrs = [f'font-family="{run.font}"', f'font-size="{_num(run.size)}"', f'fill="{run.color}"']
    if upright:
        shape = None
        attrs.append(f'y="{_num(run.glyphs[0].y)}"')
    else:
        attrs.append(f'transform="matrix({" ".join(_num(v) for v in shape)} 0 0)"')
    if run.hidden:
        attrs.append('fill-opacity="0"')
    pieces = _pieces(run.glyphs)
    chars = lambda glyphs: html.escape("".join(g.char for g in glyphs), quote=False)
    if len(pieces) == 1:
        return f'<text xml:space="preserve" {" ".join(attrs)} {_place(pieces[0], shape)}>{chars(pieces[0])}</text>'
    inner = "".join(f"<tspan {_place(p, shape)}>{chars(p)}</tspan>" for p in pieces)
    return f'<text xml:space="preserve" {" ".join(attrs)}>{inner}</text>'


def page_xhtml(page: Page, number: int) -> str:
    w, h = _num(page.width), _num(page.height)
    art = page.art.strip()
    text = "\n".join(_run_svg(r) for r in page.runs)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="{XHTML}" xmlns:epub="http://www.idpf.org/2007/ops">
<head>
<meta charset="utf-8"/>
<title>{number}</title>
<meta name="viewport" content="width={round(page.width)}, height={round(page.height)}"/>
<link rel="stylesheet" type="text/css" href="fonts.css"/>
<style>html, body {{ margin: 0; padding: 0; overflow: hidden; }} svg {{ display: block; }}</style>
</head>
<body>
<svg xmlns="{SVG}" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
{art}
{text}
</svg>
</body>
</html>
"""


def _page_name(n: int) -> str:
    return f"page{n + 1:04d}.xhtml"


def _nav(doc: fitz.Document, title: str) -> str:
    toc = [(lvl, t, p) for lvl, t, p, *_ in doc.get_toc(simple=True) if 1 <= p <= len(doc)]
    if not toc:
        toc = [(1, title or "1", 1)]
    out, depth = [], 0
    for level, text, page in toc:
        level = min(level, depth + 1)
        if level > depth:
            out.append("<ol>" * (level - depth))
        else:
            out.append("</li>" + "</ol></li>" * (depth - level))
        out.append(f'<li><a href="{_page_name(page - 1)}">{html.escape(text.strip() or str(page))}</a>')
        depth = level
    out.append("</li>" + "</ol></li>" * (depth - 1) + "</ol>")
    labels = "".join(f'<li><a href="{_page_name(n)}">{html.escape(doc[n].get_label() or str(n + 1))}</a></li>'
                     for n in range(len(doc)))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="{XHTML}" xmlns:epub="http://www.idpf.org/2007/ops">
<head><meta charset="utf-8"/><title>{html.escape(title)}</title></head>
<body>
<nav epub:type="toc" id="toc">{"".join(out)}</nav>
<nav epub:type="page-list" hidden="">
<ol>{labels}</ol>
</nav>
</body>
</html>
"""


def _fonts_css(fonts: Fonts) -> str:
    return "\n".join(f'@font-face {{ font-family: "{f.family}"; src: url("fonts/{f.family}.{f.ext}"); }}'
                     for f in fonts.book.values()) + "\n"


def _opf(title: str, authors: list[str], pages: list[Page], fonts: Fonts) -> str:
    esc = html.escape
    creators = "".join(f"<dc:creator>{esc(a)}</dc:creator>" for a in authors)
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="css" href="fonts.css" media-type="text/css"/>',
        '<item id="cover" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>',
    ]
    items += [f'<item id="{f.family}" href="fonts/{f.family}.{f.ext}" media-type="font/{f.ext}"/>'
              for f in fonts.book.values()]
    items += [f'<item id="p{n + 1}" href="{_page_name(n)}" media-type="application/xhtml+xml" properties="svg"/>'
              for n in range(len(pages))]
    spine = "".join(f'<itemref idref="p{n + 1}"/>' for n in range(len(pages)))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="{OPF_NS}" version="3.0" unique-identifier="uid" prefix="rendition: http://www.idpf.org/vocab/rendition/#">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">urn:uuid:{uuid.uuid4()}</dc:identifier>
<dc:title>{esc(title)}</dc:title>{creators}
<dc:language>und</dc:language>
<meta property="dcterms:modified">{modified}</meta>
<meta property="rendition:layout">pre-paginated</meta>
<meta property="rendition:spread">auto</meta>
<meta name="cover" content="cover"/>
</metadata>
<manifest>
{chr(10).join(items)}
</manifest>
<spine>{spine}</spine>
</package>
"""


CONTAINER = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
"""


def pdf_to_fixed_epub(in_path: str, out_path: str) -> None:
    doc = fitz.open(in_path)
    try:
        pages, fonts = read_pdf(doc)
        meta = doc.metadata or {}
        title = (meta.get("title") or "").strip() or "Untitled"
        authors = _authors(meta.get("author") or "")
        cover = doc[0].get_pixmap(dpi=COVER_DPI).tobytes("jpeg")
        with zipfile.ZipFile(out_path, "w") as book:
            book.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)
            put = lambda name, data: book.writestr(name, data, zipfile.ZIP_DEFLATED)
            put("META-INF/container.xml", CONTAINER)
            put("OEBPS/content.opf", _opf(title, authors, pages, fonts))
            put("OEBPS/nav.xhtml", _nav(doc, title))
            put("OEBPS/fonts.css", _fonts_css(fonts))
            put("OEBPS/cover.jpg", cover)
            for f in fonts.book.values():
                put(f"OEBPS/fonts/{f.family}.{f.ext}", f.data)
            for n, page in enumerate(pages):
                put(f"OEBPS/{_page_name(n)}", page_xhtml(page, n + 1))
    finally:
        doc.close()


# ---------------------------------------------------------------- the EPUB back to PDF

@dataclass
class FixedBook:
    title: str
    authors: list[str]
    pages: list[tuple[str, str]]        # (path in the zip, XHTML)
    toc: list[list]                      # [level, title, page number]
    fonts: dict[str, bytes]              # family -> font file


def _opf_path(z: zipfile.ZipFile) -> str:
    root = ET.fromstring(z.read("META-INF/container.xml"))
    return next(e.get("full-path") for e in root.iter() if e.tag.endswith("rootfile"))


def _font_faces(css: str, base: str, z: zipfile.ZipFile) -> dict[str, bytes]:
    found = {}
    for rule in re.findall(r"@font-face\s*{([^}]*)}", css):
        family = re.search(r"font-family\s*:\s*['\"]?([^;'\"]+)", rule)
        src = re.search(r"url\(\s*['\"]?([^)'\"]+)", rule)
        if family and src:
            path = posixpath.normpath(posixpath.join(base, src.group(1)))
            if path in z.namelist():
                found[family.group(1).strip()] = z.read(path)
    return found


def read_fixed_epub(path: str) -> FixedBook | None:
    """The book's pages, if every page is drawn in SVG (a fixed-layout book
    as pdf_to_fixed_epub writes it); None for any other EPUB."""
    with zipfile.ZipFile(path) as z:
        opf_path = _opf_path(z)
        base = posixpath.dirname(opf_path)
        opf = ET.fromstring(z.read(opf_path))
        o = f"{{{OPF_NS}}}"
        items = {i.get("id"): i for i in opf.iter(f"{o}item")}
        spine = [items[r.get("idref")].get("href") for r in opf.iter(f"{o}itemref") if r.get("idref") in items]
        pages = []
        for href in spine:
            name = posixpath.normpath(posixpath.join(base, href))
            text = z.read(name).decode("utf-8", errors="replace")
            if not re.search(r"<body[^>]*>\s*<svg\b", text):
                return None
            pages.append((name, text))
        fonts: dict[str, bytes] = {}
        for item in items.values():
            if item.get("media-type") == "text/css":
                css_path = posixpath.normpath(posixpath.join(base, item.get("href")))
                fonts.update(_font_faces(z.read(css_path).decode("utf-8", "replace"), posixpath.dirname(css_path), z))
        dc = "{http://purl.org/dc/elements/1.1/}"
        title = next((e.text for e in opf.iter(f"{dc}title") if e.text), "")
        authors = [e.text for e in opf.iter(f"{dc}creator") if e.text]
        nav = next((i for i in items.values() if "nav" in (i.get("properties") or "").split()), None)
        toc = []
        if nav is not None:
            nav_path = posixpath.normpath(posixpath.join(base, nav.get("href")))
            toc = _toc(z.read(nav_path).decode("utf-8", "replace"), posixpath.dirname(nav_path), [p for p, _ in pages])
        return FixedBook(title, authors, pages, toc, fonts)


def _toc(nav: str, base: str, pages: list[str]) -> list[list]:
    start = nav.find('epub:type="toc"')
    if start < 0:
        return []
    part = nav[start:nav.index("</nav>", start)]
    toc, depth = [], 0
    for tag in re.finditer(r'<(/?)ol[^>]*>|<a [^>]*href="([^"#]*)[^"]*"[^>]*>(.*?)</a>', part, re.DOTALL):
        if tag.group(2) is None:
            depth += -1 if tag.group(1) else 1
            continue
        target = posixpath.normpath(posixpath.join(base, tag.group(2)))
        if target in pages:
            title = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", tag.group(3)))).strip()
            toc.append([max(1, depth), title, pages.index(target) + 1])
    return toc


def _numbers(value: str | None) -> list[float]:
    return [float(v) for v in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", value or "")]


def _text_glyphs(text: ET.Element) -> list[Glyph]:
    """The glyphs of an SVG <text>: its own characters and those of its
    <tspan>s take the x and y given them; the rest follow (x is nan)."""
    glyphs: list[Glyph] = []

    def take(chars: str | None, xs: list[float], ys: list[float]) -> None:
        for i, c in enumerate(chars or ""):
            y = ys[i] if i < len(ys) else (glyphs[-1].y if glyphs else (ys[-1] if ys else 0.0))
            glyphs.append(Glyph(c, xs[i] if i < len(xs) else math.nan, y))

    take(text.text, _numbers(text.get("x")), _numbers(text.get("y")))
    y = _numbers(text.get("y"))
    for tspan in text:
        take(tspan.text, _numbers(tspan.get("x")), _numbers(tspan.get("y")) or y)
        take(tspan.tail, [], [])
    while glyphs and math.isnan(glyphs[0].x):
        glyphs.pop(0)      # nothing to follow
    return glyphs


def _shape_of(transform: str | None) -> tuple[float, float, float, float]:
    """The linear part of an SVG transform="matrix(...)" (upright if none)."""
    m = re.match(r"\s*matrix\(([^)]*)\)\s*$", transform or "")
    values = _numbers(m.group(1)) if m else []
    return tuple(values[:4]) if len(values) == 6 else (1.0, 0.0, 0.0, 1.0)


def read_page(xhtml: str) -> Page:
    """A page as page_xhtml wrote it: its size, its art, its text."""
    root = ET.fromstring(xhtml.encode("utf-8"))
    svg = root.find(f".//{{{SVG}}}svg")
    box = _numbers(svg.get("viewBox")) or [0, 0, *_numbers(svg.get("width")), *_numbers(svg.get("height"))]
    width, height = box[2], box[3]
    runs = []
    parents = {child: parent for parent in svg.iter() for child in parent}
    for text in list(svg.iter(f"{{{SVG}}}text")):
        glyphs = _text_glyphs(text)
        if glyphs:
            family = (text.get("font-family") or "serif").split(",")[0].strip().strip("'\"")
            size = (_numbers(text.get("font-size")) or [12.0])[0]
            a, b, c, d = _shape_of(text.get("transform"))
            for g in glyphs:
                if not math.isnan(g.x):
                    g.x, g.y = a * g.x + c * g.y, b * g.x + d * g.y
            runs.append(Run(family, (size * a, size * b, -size * c, -size * d), text.get("fill") or "#000000",
                            glyphs, hidden=text.get("fill-opacity") in ("0", "0.0")))
        parents[text].remove(text)
    ET.register_namespace("", SVG)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    art = ET.tostring(svg, encoding="unicode")
    return Page(width, height, art, runs)


GENERIC = {"serif": "tiro", "sans-serif": "helv", "monospace": "cour"}


def _rgb(color: str) -> tuple[float, float, float]:
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", color.strip())
    if not m:
        return (0, 0, 0)
    v = m.group(1)
    return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _add_contents(page: fitz.Page, ops: str) -> None:
    doc = page.parent
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, ops.encode("latin-1"))
    refs = " ".join(f"{x} 0 R" for x in [*page.get_contents(), xref])
    doc.xref_set_key(page.xref, "Contents", f"[{refs}]")


@dataclass
class PdfFont:
    """A font the PDF made from the book draws with. A PDF reads a glyph as
    one text only, so a glyph the book draws for several characters (a space
    and an em space, a hyphen and a soft hyphen) is drawn from copy k of the
    font for its k-th character, each copy with its own ToUnicode."""
    font: fitz.Font
    ligatures: dict[tuple[int, ...], int]
    texts: dict[int, list[str]] = field(default_factory=dict)      # gid -> what it is drawn for, first met first
    xrefs: dict[int, set[int]] = field(default_factory=dict)       # copy -> its font objects

    def copy_for(self, gid: int, text: str) -> int:
        texts = self.texts.setdefault(gid, [])
        if text not in texts:
            texts.append(text)
        return texts.index(text)


def _clusters_of(run: Run, font: PdfFont) -> list[tuple[int, float, float, int]]:
    """(gid, x, y, copy) to draw: a glyph with no x joins the one before,
    and if the font has a ligature for the letters, that is drawn."""
    found: list[list] = []
    for glyph in run.glyphs:
        gid = font.font.has_glyph(ord(glyph.char))
        if math.isnan(glyph.x) and found:
            found[-1][0].append(gid)
            found[-1][3] += glyph.char
        else:
            found.append([[gid], glyph.x, glyph.y, glyph.char])
    out = []
    for gids, x, y, chars in found:
        lig = font.ligatures.get(tuple(gids)) if len(gids) > 1 else None
        if lig is not None:
            out.append((lig, x, y, font.copy_for(lig, chars)))
            continue
        for gid, ch in zip(gids, chars):      # no ligature: each letter after the one before
            out.append((gid, x, y, font.copy_for(gid, ch)))
            dx, dy = run.advance(font.font.text_length(ch, 1))
            x, y = x + dx, y + dy
    return out


def _text_ops(page: fitz.Page, runs: list[Run], fonts: dict[str, PdfFont]) -> str:
    """The text of a page as PDF operators: every glyph set at its own
    point (Tm), so nothing is left to the font's widths or to rounding."""
    height = page.rect.height
    names: dict[tuple[str, int], str] = {}
    ops = ["q BT"]
    for run in runs:
        font = fonts.get(run.font)
        if font is None:
            font = fonts[run.font] = PdfFont(fitz.Font(GENERIC.get(run.font, "tiro")), {})
        r, g, b = _rgb(run.color)
        ops.append(f"{r:.3f} {g:.3f} {b:.3f} rg {3 if run.hidden else 0} Tr")
        a, b, c, d = run.matrix
        tm = f"{_num(a)} {_num(-b)} {_num(c)} {_num(-d)}"      # the page is y down, the PDF y up
        current = None
        for gid, x, y, copy in _clusters_of(run, font):
            if (run.font, copy) not in names:
                names[(run.font, copy)] = name = f"T{len(names) + 1}"
                xref = page.insert_font(fontname=name, fontbuffer=font.font.buffer + b"\0" * copy)
                font.xrefs.setdefault(copy, set()).add(xref)
            if current != (run.font, copy):
                current = (run.font, copy)
                ops.append(f"/{names[current]} 1 Tf")
            ops.append(f"{tm} {x:.3f} {height - y:.3f} Tm <{gid:04x}> Tj")
    ops.append("ET Q")
    return "\n".join(ops)


def _speak(doc: fitz.Document, fonts: dict[str, PdfFont]) -> None:
    """What each glyph reads as, in each copy of its font: a ligature its
    letters (the font's cmap names letters only), a shared glyph the
    character that copy draws it for."""
    for font in fonts.values():
        for copy, xrefs in font.xrefs.items():
            spoken = {gid: texts[copy] for gid, texts in font.texts.items()
                      if len(texts) > copy and (copy or len(texts) > 1 or len(texts[0]) > 1)}
            if not spoken:
                continue
            pairs = "".join(f"<{gid:04x}> <{text.encode('utf-16-be').hex()}>\n" for gid, text in spoken.items())
            block = f"{len(spoken)} beginbfchar\n{pairs}endbfchar\n".encode()
            for xref in xrefs:
                kind, value = doc.xref_get_key(xref, "ToUnicode")
                if kind == "xref":
                    cmap = int(value.split()[0])
                    data = doc.xref_stream(cmap)
                    if b"endcmap" in data:
                        doc.update_stream(cmap, data.replace(b"endcmap", block + b"endcmap", 1))


def fixed_epub_to_pdf(book: FixedBook, out_path: str) -> None:
    out = fitz.open()
    fonts = {family: PdfFont(fitz.Font(fontbuffer=data), font_ligatures(data)) for family, data in book.fonts.items()}
    for _, xhtml in book.pages:
        page = read_page(xhtml)
        new = out.new_page(width=page.width, height=page.height)
        art = fitz.open(stream=page.art.encode("utf-8"), filetype="svg")
        drawn = fitz.open("pdf", art.convert_to_pdf())
        new.show_pdf_page(new.rect, drawn, 0)
        if page.runs:
            _add_contents(new, _text_ops(new, page.runs, fonts))
    _speak(out, fonts)
    if book.toc:
        out.set_toc(book.toc)
    out.set_metadata({"title": book.title, "author": ", ".join(book.authors), "producer": "Local Doc Suite"})
    out.save(out_path, garbage=4, deflate=True)
    out.close()
