"""body_text.body_flow on lines as pdf_layout collects them: which lines are
the body text and how they make paragraphs."""
from app.body_text import body_flow

SIZE = 14.0
LEFT, RIGHT = 80.0, 520.0
LETTER, SPACE = 0.5 * SIZE, 0.25 * SIZE


def line(words: list[str], x0: float, baseline: float, right: float | None = None,
         size: float = SIZE, gap: float | None = None) -> dict:
    """One line as _collect_page_text gives it: a run with a box per letter.
    With right, the spaces are widened so the line ends there (justified);
    gap sets the width of every space instead."""
    width = sum(len(w) for w in words) * LETTER
    if gap is None:
        gap = SPACE if right is None or len(words) < 2 else (right - x0 - width) / (len(words) - 1)
    text, chars, x = "", [], x0
    for n, word in enumerate(words):
        if n:
            text += " "
            chars.append((x, x + gap))
            x += gap
        for ch in word:
            text += ch
            chars.append((x, x + LETTER))
            x += LETTER
    return {"runs": [{"text": text, "size": size, "font": "Serif", "fam": "serif", "bold": False,
                      "italic": False, "color": "000000", "x0": x0, "x1": x, "origin_y": baseline,
                      "chars": chars}]}


def full(n: int, x0: float, baseline: float) -> dict:
    """A justified line of n words that ends at the column's right edge."""
    return line(["word"] * n, x0, baseline, RIGHT)


def paragraphs(segments) -> list[list[int]]:
    return [[ln.index for ln in p.lines] for p in body_flow(segments).paragraphs]


def test_a_line_with_its_letters_set_far_apart_is_not_body_text():
    """A signature line: a title, a long run of spaces, the name ending at
    the right margin."""
    signature = line(["Head", "of", "office", "Name"], LEFT, 150, RIGHT)
    assert signature["runs"][0]["x1"] == RIGHT
    segments = [full(12, LEFT + 30, 100), full(14, LEFT, 116), line(["end."], LEFT, 132), signature]
    assert 3 not in body_flow(segments).used


def test_an_indent_alone_starts_a_paragraph():
    """The paragraph before ends with a full line."""
    segments = [full(12, LEFT + 30, 100), full(14, LEFT, 116),
                full(12, LEFT + 30, 132), full(14, LEFT, 148), line(["end."], LEFT, 164)]
    assert paragraphs(segments) == [[0, 1], [2, 3, 4]]


def test_a_short_line_alone_ends_a_paragraph():
    """Block paragraphs: no indent, no space between them."""
    segments = [full(14, LEFT, 100), full(14, LEFT, 116), line(["end."], LEFT, 132),
                full(14, LEFT, 148), line(["end."], LEFT, 164)]
    assert paragraphs(segments) == [[0, 1, 2], [3, 4]]


def test_a_line_is_the_size_of_most_of_its_letters():
    """A line that opens with a small footnote mark is still body text."""
    marked = full(14, LEFT, 116)
    mark = dict(marked["runs"][0], text="1", size=9.0, x1=LEFT + 4, chars=[(LEFT, LEFT + 4)])
    marked["runs"][0] = dict(marked["runs"][0], x0=LEFT + 4)
    marked["runs"].insert(0, mark)
    segments = [full(12, LEFT + 30, 100), marked, line(["end."], LEFT, 132)]
    assert 1 in body_flow(segments).used
