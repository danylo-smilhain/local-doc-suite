"""The body text of a typeset page as the document's own paragraphs, for
PDF -> Word (with OCR): justified, indented, editable, breaking into the
same lines as the PDF when the word processor has the same font.

Glossary
- line: one segment of pdf_layout._collect_page_text: runs on one baseline.
- ink edges: where a line's first and last visible letters begin and end
  (a trailing space, widened in a justified line, is not ink).
- body size: the type size most of the page's letters are set in.
- column: the left and right edges the page's body lines share.
- body line: a line in the body size, starting in the column, with no other
  line on its baseline (a header set in two columns is not body text).
- paragraph: body lines one after another; a new one starts at an indented
  line, after a line that ends short of the column, at a larger gap or at a
  change of size.
- pitch: the distance between the baselines of a paragraph's lines.
- break by hand: a line broken where the next line's first word would have
  fitted on it (Shift+Enter in Word); the paragraph keeps it as a line break,
  or the word processor would pull the word up.
"""
from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import dataclass, field
from itertools import pairwise

EDGE_PT = 2.0            # edges this close are the same edge
JUSTIFIED_PT = 1.0       # a line ending this close to the column's right edge is full
SAME_SIZE_PT = 0.3
MAX_GAP_PITCHES = 1.45   # a larger gap between lines starts a paragraph
SET_APART_SIZES = 3.0    # letters this far apart in a line were placed, not set (a signature line)
SHRINK = 0.3             # a word processor may narrow a justified line's spaces this much to fit a word


@dataclass(frozen=True)
class Line:
    index: int           # the segment's place in the page's list
    runs: tuple
    left: float
    right: float
    baseline: float
    size: float
    words: tuple         # the advance of each word, in the PDF's own font (empty if unknown)


@dataclass
class Paragraph:
    lines: list[Line]
    align: str           # "both" (justified) or "left"
    indent: float        # first line from the column's left edge, pt
    pitch: float
    breaks: frozenset = frozenset()      # lines (by place) broken by hand

    @property
    def runs(self) -> list[dict]:
        """The lines' runs one after another: a space where a line wraps,
        a line break ("br") where it was broken by hand."""
        runs: list[dict] = []
        for n, line in enumerate(self.lines):
            if n - 1 in self.breaks:
                runs.append(dict(runs[-1], text="", br=True))
            elif n and not runs[-1]["text"].endswith(("\u00ad", " ")):
                runs.append(dict(runs[-1], text=" "))
            runs += [dict(r) for r in line.runs]
        return runs


@dataclass
class Flow:
    left: float
    right: float
    paragraphs: list[Paragraph] = field(default_factory=list)

    @property
    def used(self) -> set[int]:
        return {line.index for p in self.paragraphs for line in p.lines}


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


def _space(runs) -> float | None:
    """The width of a space of a line set with its natural spaces."""
    widths = [x1 - x0 for r in runs if r.get("chars") and len(r["chars"]) == len(r["text"])
              for ch, (x0, x1) in zip(r["text"], r["chars"]) if ch == " "]
    return statistics.median(widths) if widths else None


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
                _words(runs))


def _common(values: list[float]) -> tuple[float, int]:
    """The value most others lie within EDGE_PT of, and how many do."""
    best, count = values[0], 0
    for v in values:
        near = [w for w in values if abs(w - v) <= EDGE_PT]
        if len(near) > count:
            best, count = min(near), len(near)
    return best, count


def body_flow(segments: list[dict]) -> Flow | None:
    """The page's column and its paragraphs; None when the page has no body
    text set in a column (a title page, a form, a slide)."""
    lines = [ln for ln in (_line(i, s) for i, s in enumerate(segments)) if ln]
    if not lines:
        return None
    letters = Counter()
    for ln in lines:
        letters[ln.size] += sum(len(r["text"]) for r in ln.runs)
    size = letters.most_common(1)[0][0]
    alone = [ln for ln in lines if abs(ln.size - size) <= SAME_SIZE_PT
             and _widest_gap(ln.runs) < SET_APART_SIZES * size
             and not any(o is not ln and abs(o.baseline - ln.baseline) < 0.5 * size for o in lines)]
    if len(alone) < 2:
        return None
    right, full = _common([ln.right for ln in alone])
    if full < 2:
        return None
    lefts = [ln.left for ln in alone]
    shared = [v for v in lefts if sum(abs(w - v) <= EDGE_PT for w in lefts) >= 2]
    if not shared:
        return None
    left = min(shared)      # the column's edge; an indented first line starts right of it
    body = sorted((ln for ln in alone if left - EDGE_PT <= ln.left <= left + 6 * size
                   and ln.right <= right + EDGE_PT), key=lambda ln: ln.baseline)
    flow = Flow(left, right)
    groups: list[list[Line]] = []
    for ln in body:
        prev = groups[-1][-1] if groups else None
        if (prev is None or ln.left > left + EDGE_PT or prev.right < right - JUSTIFIED_PT
                or ln.baseline - prev.baseline > MAX_GAP_PITCHES * 1.2 * size):
            groups.append([ln])
        else:
            groups[-1].append(ln)
    gaps = [b.baseline - a.baseline for g in groups for a, b in pairwise(g)]
    typical = statistics.median(gaps) if gaps else 1.15 * size
    natural = [w for g in groups for w in [_space(g[-1].runs)] if w] or [0.25 * size]
    space = statistics.median(natural)
    for g in groups:
        inner = [b.baseline - a.baseline for a, b in pairwise(g)]
        full_lines = all(ln.right >= right - JUSTIFIED_PT for ln in g[:-1])
        flow.paragraphs.append(Paragraph(g, "both" if len(g) > 1 and full_lines else "left",
                                         g[0].left - left, statistics.median(inner) if inner else typical,
                                         _broken_by_hand(g, right, space)))
    return flow


def _broken_by_hand(lines: list[Line], right: float, space: float) -> frozenset:
    """The lines the next line's first word would have fitted on, its spaces
    narrowed by up to SHRINK: a word processor would pull the word up."""
    found = set()
    for n, (a, b) in enumerate(pairwise(lines)):
        if a.words and b.words:
            wanted = sum(a.words) + len(a.words) * space * (1 - SHRINK) + b.words[0]
            if wanted <= right - a.left:
                found.add(n)
    return frozenset(found)
