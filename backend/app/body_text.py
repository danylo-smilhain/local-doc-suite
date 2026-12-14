"""The text of a typeset page as the document's own paragraphs, for
PDF -> Word (with OCR): aligned, indented, bulleted, editable, breaking into
the same lines as the PDF when the word processor has the same font.

Glossary
- line: one segment of pdf_layout._collect_page_text: runs on one baseline.
- ink edges: where a line's first and last visible letters begin and end
  (a trailing space, widened in a justified line, is not ink).
- start: where a line begins, its typed leading spaces included: a word
  processor centres a line with them.
- body size: the type size most of the page's letters are set in.
- column: the left and right edges the page's body-size lines share; no
  narrower than its widest row set from its left edge.
- flow line: a line inside the column, its letters not set far apart, with
  nothing else on its baseline but, at most, a tail.
- tail: text on a line's baseline that ends at the column's right edge (a
  date after a job title): the line's text, a tab, the tail on a right tab.
- wrap: a line ends where it does because the next line's first word would
  not have fitted on it. A line the next word would have fitted on ends a
  paragraph, or, if it is full, was broken by hand.
- bullet: a mark ("•") opening a paragraph whose wrapped lines start where
  the text after it does: a list paragraph with a hanging indent.
- paragraph: flow lines that wrap one into the next, in one size, at an even
  pitch, their wrapped lines starting at one left edge.
- pitch: the distance between the baselines of a paragraph's lines.
- stamp: small print (not the body size) set in two columns somewhere, and
  the small print lines next to it (a document system's stamp, a footer):
  all of it stays where it was printed, none of it is flow.
- head picture: a picture above the page's first flow line, inside the
  column, with no text beside it and no other picture beside it (a coat
  of arms, a logo): the document's first paragraphs, centred or indented.
- break by hand: a full line the next word would have fitted on, or whose
  trailing spaces run on past the column's edge (Word fills a line broken
  by Shift+Enter out with spaces): the paragraph keeps a line break there.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from itertools import pairwise

EDGE_PT = 2.0            # edges this close are the same edge
SAME_SIZE_PT = 0.3
GAP_PT = 1.0             # a gap this much over the pitch starts a paragraph (space before or after)
SET_APART_SIZES = 3.0    # letters this far apart in a line were placed, not set (a signature line)
SHRINK = 0.25            # Word narrows a justified line's spaces up to 20% to fit a word, LibreOffice
                         # (which kerns) a little more: a full line the next word would fit on within
                         # this keeps a line break, so both break where the PDF does
SPACE_EM = 0.25          # a space's width, em (Times 0.25, Arial 0.278: SHRINK covers the difference)
FILLED_EM = 0.6          # trailing spaces this far past the column's edge fill out a line broken by hand
DESCENT_EM = 0.216       # below the baseline, em: where a line's box ends
LEADING = 1.15           # a line's natural height, em: a paragraph of one line has no pitch of its own
BULLETS = "•◦▪●■–—-*·"


@dataclass(frozen=True)
class Line:
    index: int           # the segment's place in the page's list
    runs: tuple
    left: float
    right: float         # with a tail, the tail's
    baseline: float
    size: float
    words: tuple         # the advance of each word, in the PDF's own font (empty if unknown)
    tail: tuple = ()     # runs on the right tab
    tail_index: int = -1
    reach: float = 0.0   # where the line's trailing spaces end
    start: float = 0.0   # where its leading spaces begin (its left without any)


@dataclass(frozen=True)
class Picture:
    index: int           # its place in the pictures given
    x0: float
    y0: float
    x1: float
    y1: float
    align: str           # "center" or "left"
    left: float          # where it starts, from the column's left edge, pt


@dataclass
class Paragraph:
    lines: list[Line]
    align: str           # "center", "both" (justified) or "left"
    left: float          # where the wrapped lines start, from the column's left edge, pt
    first: float         # the first line from there (negative: hanging), pt
    pitch: float
    breaks: frozenset = frozenset()      # lines (by place) broken by hand
    bullet: str = ""     # the list mark, taken out of the text
    tab: float = 0.0     # a right tab stop, from the column's left edge (0: none)

    @property
    def runs(self) -> list[dict]:
        """The lines' runs one after another: a space where a line wraps,
        a line break ("br") where it was broken by hand, a tab ("tab")
        before a tail; the bullet left out. Runs of spaces are the
        document's own (a number line set with them) but in a justified
        paragraph, where they are a PDF's filler."""
        runs: list[dict] = []
        for n, line in enumerate(self.lines):
            if n - 1 in self.breaks:
                runs.append(dict(runs[-1], text="", br=True))
            elif n and not runs[-1]["text"].endswith(("\u00ad", " ")):
                runs.append(dict(runs[-1], text=" "))
            own = [dict(r) for r in line.runs]
            if n == 0 and self.bullet:
                own = _without_bullet(own)
            elif n == 0 and self.align == "center" and own[0].get("lead"):
                own[0] = dict(own[0], text=own[0]["lead"] + own[0]["text"])     # centred with them
            runs += own
            if line.tail:
                runs.append(dict(runs[-1], text="", tab=True))
                runs += [dict(r) for r in line.tail]
        return _single_spaces(runs) if self.align == "both" else runs


@dataclass
class Flow:
    left: float
    right: float
    top: float           # the top of the first head picture, else of the first flow line
    bottom: float        # the bottom of the last flow line
    paragraphs: list[Paragraph] = field(default_factory=list)
    pictures: list[Picture] = field(default_factory=list)      # the head pictures, top down

    @property
    def used(self) -> set[int]:
        return {i for p in self.paragraphs for line in p.lines for i in (line.index, line.tail_index) if i >= 0}


def _single_spaces(runs: list[dict]) -> list[dict]:
    """One space between words: a PDF may widen a justified line's spaces
    with filler spaces after them ("reports  with"), which are not text."""
    out, after_space = [], False
    for r in runs:
        if r.get("br") or r.get("tab"):
            out.append(r)
            after_space = False
            continue
        text = re.sub(r" {2,}", " ", r["text"])
        if after_space:
            text = text.lstrip(" ")
        if text:
            out.append(dict(r, text=text))
            after_space = text.endswith(" ")
    return out


def _without_bullet(runs: list[dict]) -> list[dict]:
    head = runs[0]["text"].lstrip()
    runs[0] = dict(runs[0], text=head[1:].lstrip(), chars=None)
    return [r for r in runs if r["text"]] or runs[:1]


def _widest_gap(runs) -> float:
    """The widest space between two letters of a line."""
    ink = sorted((x0, x1) for r in runs if r.get("chars")
                 for ch, (x0, x1) in zip(r["text"], r["chars"]) if not ch.isspace())
    return max((b[0] - a[1] for a, b in pairwise(ink)), default=0.0)


def _words(runs) -> tuple:
    """Each word's advance, from its letters' boxes (a box is the letter's
    advance in the PDF's font); empty when a run has no letters' boxes."""
    if not all(r.get("chars") and len(r["chars"]) == len(r["text"]) for r in runs):
        return ()
    words, width = [], 0.0
    for r in runs:
        for ch, (x0, x1) in zip(r["text"], r["chars"]):
            if ch.isspace():
                if width:
                    words.append(width)
                width = 0.0
            else:
                width += x1 - x0
    return (*words, width) if width else tuple(words)


def _line(index: int, seg: dict) -> Line | None:
    runs = [r for r in seg.get("runs", []) if r.get("text")]
    inked = [r for r in runs if r["text"].strip()]
    if not inked:
        return None
    last = inked[-1]
    right = last["chars"][-1][1] if last.get("chars") else last["x1"]
    weight = Counter()
    for r in inked:
        weight[round(r["size"], 1)] += len(r["text"])
    return Line(index, tuple(runs), inked[0]["x0"], right, inked[0]["origin_y"], weight.most_common(1)[0][0],
                _words(runs), reach=max(right, last["x1"]), start=inked[0].get("start", inked[0]["x0"]))


def _common(values: list[float]) -> tuple[float, int]:
    """The edge most values lie within EDGE_PT of (their mean: lines stand
    a little off their edge, either way), and how many do."""
    best, count = values[0], 0
    for v in values:
        near = [w for w in values if abs(w - v) <= EDGE_PT]
        if len(near) > count:
            best, count = statistics.fmean(near), len(near)
    return best, count


def _column(lines: list[Line], size: float) -> tuple[float, float] | None:
    body = [ln for ln in lines if abs(ln.size - size) <= SAME_SIZE_PT and _widest_gap(ln.runs) < SET_APART_SIZES * size]
    if len(body) < 2:
        return None
    right, full = _common([ln.right for ln in body])
    lefts = [ln.left for ln in body]
    shared = [v for v in lefts if sum(abs(w - v) <= EDGE_PT for w in lefts) >= 2]
    if full < 2 or not shared:
        return None
    first = min(shared)      # the column's edge is the leftmost one lines share (an indent is right of it)
    left = statistics.fmean([v for v in lefts if abs(v - first) <= EDGE_PT])
    return left, max(right, _widest_row(lines, left))


def _widest_row(lines: list[Line], left: float) -> float:
    """Where the widest row set from the column's left edge ends: a column
    holds its rows, whatever ends some of them share by chance (a page of
    label and value lines, ragged, none full)."""
    by_row: dict[int, list[Line]] = {}
    for ln in sorted(lines, key=lambda ln: ln.baseline):
        row = next((k for k, r in by_row.items() if abs(r[0].baseline - ln.baseline) < 0.5 * ln.size), len(by_row))
        by_row.setdefault(row, []).append(ln)
    return max((max(ln.right for ln in row) for row in by_row.values()
                if abs(min(ln.left for ln in row) - left) <= EDGE_PT
                and all(_widest_gap(ln.runs) < SET_APART_SIZES * ln.size for ln in row)), default=0.0)


def _flow_lines(lines: list[Line], left: float, right: float, size: float) -> list[Line]:
    """The lines inside the column, one to a baseline; a line and a tail
    ending at the column's edge make one line; no line of a stamp."""
    inside = [ln for ln in lines if ln.left >= left - EDGE_PT and ln.right <= right + EDGE_PT
              and _widest_gap(ln.runs) < SET_APART_SIZES * ln.size]
    rows: dict[int, list[Line]] = {}
    for ln in sorted(lines, key=lambda ln: ln.baseline):
        row = next((k for k in rows if abs(rows[k][0].baseline - ln.baseline) < 0.5 * ln.size), None)
        rows.setdefault(row if row is not None else len(rows), []).append(ln)
    found, split = [], []
    for row in rows.values():
        row = sorted(row, key=lambda ln: ln.left)
        if len(row) == 1 and row[0] in inside:
            found.append(row[0])
        elif (len(row) == 2 and row[0] in inside and row[1] in inside
              and abs(row[1].right - right) <= EDGE_PT and row[1].left - row[0].right > 2 * row[0].size):
            head, tail = row
            found.append(Line(head.index, head.runs, head.left, tail.right, head.baseline, head.size,
                              head.words, tuple(tail.runs), tail.index, start=head.start))
        elif len(row) > 1:
            split.append(row[0])
    stamped = {ln.index for ln in _stamps(lines, split, size)}
    return sorted((ln for ln in found if ln.index not in stamped), key=lambda ln: ln.baseline)


def _stamps(lines: list[Line], split: list[Line], size: float) -> list[Line]:
    """The lines of every stamp: the small print around a row set in two
    columns, line after line in its size, each under 2 sizes below the last."""
    by_baseline = sorted(lines, key=lambda ln: ln.baseline)
    out = []
    for seed in split:
        if abs(seed.size - size) <= SAME_SIZE_PT:
            continue
        at = by_baseline.index(seed)
        for step in (-1, 1):
            last, k = seed, at
            while 0 <= k < len(by_baseline):
                ln = by_baseline[k]
                if abs(ln.size - seed.size) > SAME_SIZE_PT or abs(ln.baseline - last.baseline) >= 2 * seed.size:
                    break
                out.append(ln)
                last, k = ln, k + step
    return out


def _bullet_text_x(line: Line) -> float | None:
    """Where the text after a line's bullet starts; None if it has none."""
    run = line.runs[0]
    text = run["text"].lstrip()
    if len(text) < 2 or text[0] not in BULLETS or not text[1].isspace() or not run.get("chars"):
        return None
    lead = len(run["text"]) - len(text)
    rest = text[1:].lstrip()
    at = lead + len(text) - len(rest)
    if at < len(run["chars"]) and len(run["chars"]) == len(run["text"]):
        return run["chars"][at][0]
    return None


def _fits(a: Line, b: Line, right: float, shrink: float) -> bool:
    """b's first word would have fitted on a (its spaces narrowed by shrink).
    A bulleted line is measured from where its text starts (a tab after
    the bullet is wider than a space)."""
    if not (a.words and b.words):
        return False
    start, words = a.left, a.words
    text_x = _bullet_text_x(a)
    if text_x is not None:
        start, words = text_x, a.words[1:]
    wanted = sum(words) + len(words) * SPACE_EM * a.size * (1 - shrink) + b.words[0]
    return wanted <= right - start


def body_flow(segments: list[dict], pictures: list = ()) -> Flow | None:
    """The page's column, its head pictures and its paragraphs; None when
    the page has no text set in a column (a title page, a form, a slide).
    pictures: the page's pictures, (x0, y0, x1, y1) in pt."""
    lines = [ln for ln in (_line(i, s) for i, s in enumerate(segments)) if ln]
    if not lines:
        return None
    letters = Counter()
    for ln in lines:
        letters[ln.size] += sum(len(r["text"]) for r in ln.runs)
    size = letters.most_common(1)[0][0]
    column = _column(lines, size)
    if column is None:
        return None
    left, right = column
    flow_lines = _flow_lines(lines, left, right, size)
    if not flow_lines:
        return None
    gaps = [b.baseline - a.baseline for a, b in pairwise(flow_lines)
            if abs(a.size - b.size) <= SAME_SIZE_PT and b.baseline - a.baseline < 1.6 * a.size]
    leading = statistics.median(gaps) / size if gaps else LEADING      # the page's pitch, em
    flow = Flow(left, right, 0.0, max(ln.baseline + DESCENT_EM * ln.size for ln in flow_lines))
    for group in _paragraphs(flow_lines, left, right, leading):
        flow.paragraphs.append(_paragraph(group, left, right))
    first = flow.paragraphs[0]
    flow.top = first.lines[0].baseline - first.pitch + DESCENT_EM * first.lines[0].size
    flow.pictures = _head_pictures(pictures, lines, flow.top, left, right)
    if flow.pictures:
        flow.top = flow.pictures[0].y0
    return flow


def _head_pictures(pictures, lines: list[Line], top: float, left: float, right: float) -> list[Picture]:
    """The pictures above the first flow line's top, top down: inside the
    column, with no text and no other picture beside them (a line's box:
    its natural height, ending its descent below its baseline)."""
    def beside(y0, y1, a0, a1):
        return a0 < y1 and y0 < a1

    out = []
    for n, (x0, y0, x1, y1) in enumerate(pictures):
        if (y1 > top or x0 < left - EDGE_PT or x1 > right + EDGE_PT
                or any(beside(y0, y1, ln.baseline - (LEADING - DESCENT_EM) * ln.size, ln.baseline + DESCENT_EM * ln.size)
                       for ln in lines)
                or any(beside(y0, y1, b[1], b[3]) for k, b in enumerate(pictures) if k != n)):
            continue
        centred = abs((x0 + x1) / 2 - (left + right) / 2) <= EDGE_PT
        out.append(Picture(n, x0, y0, x1, y1, "center" if centred else "left", 0.0 if centred else x0 - left))
    return sorted(out, key=lambda p: p.y0)


def _paragraphs(lines: list[Line], left: float, right: float, leading: float) -> list[list[Line]]:
    groups: list[list[Line]] = []
    for ln in lines:
        group = groups[-1] if groups else None
        if group is None or not _continues(group, ln, left, right, leading):
            groups.append([ln])
        else:
            group.append(ln)
    return groups


def _continues(group: list[Line], ln: Line, left: float, right: float, leading: float) -> bool:
    """ln is the next line of the paragraph group has begun (leading: the
    page's pitch, em, for a group of one line)."""
    prev = group[-1]
    pitch = prev.baseline - group[-2].baseline if len(group) > 1 else leading * prev.size
    if (prev.tail or ln.tail or abs(ln.size - prev.size) > SAME_SIZE_PT
            or ln.baseline - prev.baseline > pitch + GAP_PT):
        return False
    if len(group) > 1:
        starts = [group[1].left]
    else:      # after a first line: the column's edge, the first line's own (an indented block), or after a bullet
        starts = [left, group[0].left, _bullet_text_x(group[0])]
    if not any(s is not None and abs(ln.left - s) <= EDGE_PT for s in starts):
        return False
    full = prev.right >= right - EDGE_PT
    return full or not _fits(prev, ln, right, 0.0)


def _centred(ln: Line, left: float, right: float) -> bool:
    return (ln.right < right - EDGE_PT and ln.start > left + EDGE_PT
            and abs((ln.start + ln.right) / 2 - (left + right) / 2) <= EDGE_PT)


def _paragraph(group: list[Line], left: float, right: float) -> Paragraph:
    inner = [b.baseline - a.baseline for a, b in pairwise(group)]
    pitch = statistics.median(inner) if inner else LEADING * group[0].size
    head = group[0]
    bullet_x = _bullet_text_x(head)
    tab = right - left if head.tail else 0.0
    if all(_centred(ln, left, right) for ln in group):
        return Paragraph(group, "center", 0.0, 0.0, pitch)
    full = all(ln.right >= right - EDGE_PT for ln in group[:-1])
    align = "both" if len(group) > 1 and full else "left"
    breaks = _broken_by_hand(group, right) if align == "both" else frozenset()
    if bullet_x is not None:
        mark = head.runs[0]["text"].lstrip()[0]
        return Paragraph(group, align, bullet_x - left, head.left - bullet_x, pitch, breaks, mark, tab)
    wrapped = statistics.median(ln.left for ln in group[1:]) if len(group) > 1 else left
    if abs(wrapped - left) <= EDGE_PT:
        wrapped = left      # at the column's edge, a little off as lines stand
    return Paragraph(group, align, wrapped - left, head.left - wrapped, pitch, breaks, "", tab)


def _broken_by_hand(lines: list[Line], right: float) -> frozenset:
    """The full lines the next line's first word would have fitted on, its
    spaces narrowed by up to SHRINK (a word processor would pull the word
    up), or whose trailing spaces run on past the column's edge."""
    return frozenset(n for n, (a, b) in enumerate(pairwise(lines))
                     if _fits(a, b, right, SHRINK) or a.reach > right + FILLED_EM * a.size)
