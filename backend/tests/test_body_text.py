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


def test_a_bullet_s_wrapped_line_stays_in_its_item():
    """The text after a bullet starts at a tab, further than a space: the
    first line is measured from there, or the next word seems to fit and
    the item falls apart."""
    text_x = LEFT + 22                       # the bullet at LEFT + 3, its text 19 pt on
    bullet = line(["\u2022"] + ["word"] * 12, LEFT + 3, 100)
    run = bullet["runs"][0]
    shift = text_x - run["chars"][2][0]
    run["chars"] = run["chars"][:1] + [(run["chars"][1][0], text_x)] + [(a + shift, b + shift) for a, b in run["chars"][2:]]
    run["x1"] = run["chars"][-1][1]
    wrapped = line(["w" * 6], text_x, 116)      # 42 pt: 2 pt too long for the room left after the text
    segments = [full(12, LEFT + 30, 54), full(14, LEFT, 70), line(["end."], LEFT, 86), bullet, wrapped]
    assert paragraphs(segments)[-1] == [3, 4]


def test_a_full_line_a_word_processor_might_add_to_keeps_its_break():
    """The next word fits if the spaces narrow by 22%: Word would not take
    it (20% at most), LibreOffice would; a line break keeps the PDF's line
    in both."""
    first = full(12, LEFT + 30, 100)
    room = RIGHT - (LEFT + 30)
    words = 12 * 4 * LETTER
    spaces = 12 * SPACE
    word = round((room - words - spaces * (1 - 0.22)) / LETTER)      # fits at 22%
    segments = [first, line(["w" * word] + ["word"] * 12, LEFT, 116, RIGHT), line(["w" * 20, "end."], LEFT, 132),
                full(14, LEFT, 150)]
    flow = body_flow(segments)
    assert flow.paragraphs[0].breaks == {0}


def test_a_change_of_size_alone_starts_a_paragraph():
    """A full-width line in a larger size, the text right under it."""
    segments = [line(["Title"] * 15, LEFT, 100, RIGHT, size=18.0), full(14, LEFT, 116), line(["end."], LEFT, 132),
                full(14, LEFT, 148), line(["end."], LEFT, 164)]
    assert paragraphs(segments)[:2] == [[0], [1, 2]]


def test_a_line_with_a_date_on_the_right_is_a_paragraph_of_its_own():
    """Title, tab, date: it ends at the column's edge, yet nothing wraps
    into or out of it."""
    title = line(["Company", "and", "role"], LEFT, 116)
    date = line(["01.01.2026"], RIGHT - 10 * LETTER, 116)
    segments = [full(12, LEFT + 30, 84), line(["end."], LEFT, 100), title, date, full(14, LEFT, 132),
                line(["end."], LEFT, 148)]
    groups = paragraphs(segments)
    assert [2] in groups and [4, 5] in groups


def test_small_print_in_two_columns_is_a_stamp_left_where_it_is():
    """Under the body: a stamp's lines in small print, its last row in two
    columns (the lines over it go with it, a body-size line over them does
    not); and, in the body's own size, a row in two columns that is not."""
    small = 9.0
    segments = [full(12, LEFT + 30, 100), full(14, LEFT, 116), line(["end."], LEFT, 132),
                line(["Head"], LEFT, 148), line(["Name"], LEFT + 150, 148),     # the body's size: its row alone
                line(["after."], LEFT, 164),
                line(["Signed", "today."], LEFT, 292),        # the body's size, close over the stamp
                line(["Certificate", "0000"], LEFT + 60, 300, size=small),
                line(["Signer"], LEFT + 60, 311, size=small),
                line(["System"], LEFT + 60, 322, size=small), line(["Office"], LEFT + 300, 322, size=small),
                line(["Far", "below"], LEFT + 60, 400, size=small)]
    used = body_flow(segments).used
    assert {5, 6, 11} <= used and not used & {3, 4, 7, 8, 9, 10}


def test_a_picture_over_the_text_opens_the_page():
    """A coat of arms centred over the text and a logo at an indent open
    the page; a picture beside a line of text, or beside another picture,
    stays where it is."""
    segments = [line(["Heading"], LEFT + 100, 100), full(12, LEFT + 30, 140), full(14, LEFT, 156),
                line(["end."], LEFT, 172)]
    centre = (LEFT + RIGHT) / 2
    pictures = [(centre - 30, 10, centre + 30, 50),      # centred over the text
                (LEFT + 20, 55, LEFT + 60, 75),          # at an indent
                (LEFT, 88, LEFT + 40, 104),              # beside the heading
                (LEFT - 50, 0, LEFT - 10, 8),            # in the margin
                (LEFT, 300, LEFT + 40, 340)]             # under the text
    flow = body_flow(segments, pictures)
    assert [(p.index, p.align, p.left) for p in flow.pictures] == [(0, "center", 0.0), (1, "left", 20.0)]
    assert flow.top == 10
    assert body_flow(segments).top > 50
    beside = body_flow(segments, [*pictures, (RIGHT - 40, 20, RIGHT, 30)])      # by the coat of arms
    assert [p.index for p in beside.pictures] == [1]
    assert [p.index for p in body_flow(segments, pictures[1::-1]).pictures] == [1, 0]     # top down


def test_a_line_typed_with_spaces_in_front_is_centred_with_them():
    """pdf_layout moves typed leading spaces into the line's left ("start"
    keeps where they began): the line is centred with them, and keeps them."""
    words = ["e-mail:", "office"]
    width = sum(len(w) for w in words) * LETTER + SPACE
    start = (LEFT + RIGHT) / 2 - (width + 2 * SPACE) / 2       # two spaces, then the words
    centred = line(words, start + 2 * SPACE, 120)
    centred["runs"][0].update(lead="  ", start=start)
    segments = [full(12, LEFT + 30, 100), centred, full(12, LEFT + 30, 140), full(14, LEFT, 156),
                line(["end."], LEFT, 172)]
    para = next(p for p in body_flow(segments).paragraphs if p.lines[0].index == 1)
    assert para.align == "center"
    assert para.runs[0]["text"].startswith("  e-mail:")


def test_a_picture_just_over_a_line_s_capitals_opens_the_page():
    """A coat of arms ending under the top of the first line's em, but over
    its natural line box (the line's height, ending its descent below the
    baseline), as on the ministry's form: 0.4 pt into the em."""
    segments = [line(["HEADING"], LEFT + 150, 100, size=16.0), full(12, LEFT + 30, 140), full(14, LEFT, 156),
                line(["end."], LEFT, 172)]
    centre = (LEFT + RIGHT) / 2
    flow = body_flow(segments, [(centre - 30, 10, centre + 30, 100 - 16.0 + 0.4)])
    assert [p.index for p in flow.pictures] == [0]


def test_a_line_typed_with_spaces_in_front_keeps_its_indent_not_its_spaces():
    """Not centred, its leading spaces are where its left is (the paragraph's
    indent), not text too."""
    indented = line(["Typed", "in."], LEFT + 40, 120)
    indented["runs"][0].update(lead="  ", start=LEFT + 40 - 2 * SPACE)
    segments = [full(12, LEFT + 30, 100), indented, full(12, LEFT + 30, 140), full(14, LEFT, 156),
                line(["end."], LEFT, 172)]
    para = next(p for p in body_flow(segments).paragraphs if p.lines[0].index == 1)
    assert para.align == "left" and para.runs[0]["text"].startswith("Typed")


def test_a_column_is_as_wide_as_its_widest_row():
    """Label and value lines, ragged, none full; two end together by chance.
    The column holds every row set from its left edge: as wide as the
    widest (here a row with a name set right), each line a paragraph."""
    segments = [line(["Label:", "value"], LEFT, 100), line(["Other", "label:", "x"], LEFT, 116),
                line(["Label:", "value"], LEFT, 132),                        # ends where the first does
                line(["A", "long", "label:"] + ["value"] * 5, LEFT, 148), line(["Short."], LEFT, 164),
                line(["Manager"], LEFT, 200), line(["Name"], RIGHT - 4 * LETTER, 200)]
    flow = body_flow(segments)
    assert flow.right == RIGHT
    assert [[ln.index for ln in p.lines] for p in flow.paragraphs] == [[0], [1], [2], [3], [4], [5]]
    margin = line(["Page", "1"], RIGHT - 20, 240)                  # not from the left edge, out in the margin
    spaced = line(list("LETTERSSPACED"), LEFT, 60, gap=4 * SIZE)   # from the left edge, set far apart
    assert margin["runs"][0]["x1"] > RIGHT and spaced["runs"][0]["x1"] > RIGHT
    assert body_flow([spaced, *segments, margin]).right == RIGHT
