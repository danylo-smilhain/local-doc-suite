"""Tiny generated input files for the characterization tests.

Every builder writes one small file into ``directory`` and returns its path.
Nothing here depends on the application code, so the same fixtures keep
working while the backend is refactored.
"""
from __future__ import annotations

import io
import itertools
import shutil
import subprocess
import zipfile
from pathlib import Path

DEJAVU = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
DEJAVU_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

PDF_TEXT = "Quarterly report about apples and oranges"
DOCX_TEXT = "Hello from a Word document"
PPTX_TITLE = "Slide title alpha"
EPUB_TITLE = "Chapter One"
EPUB_TEXT = "The quick brown fox jumps over the lazy dog."
FB2_AUTHOR_FIRST = "Ivan"
FB2_AUTHOR_LAST = "Petrenko"
FB2_TITLE = "Forest Tales"
FB2_TEXT = "Once upon a time in a green forest."
HTML_TEXT = "Plain web page paragraph"
TELEGRAM_CHAT = "Family Chat"
TELEGRAM_AUTHOR = "Olena"
TELEGRAM_MESSAGE = "See you tomorrow at noon"
OCR_WORD = "INVOICE"
CYRILLIC_TEXT = (
    "Привіт, світе! Це перевірка кодування тексту для конвертера.\n"
    "Він має визначити кодування і зберегти всі літери правильно.\n"
)


def _font():
    from PIL import ImageFont
    try:
        return ImageFont.truetype(DEJAVU, 64)
    except OSError:
        return ImageFont.load_default()


def text_pdf(directory: Path, name: str = "text.pdf", text: str = PDF_TEXT, pages: int = 1) -> Path:
    import fitz
    path = directory / name
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), f"{text} page {i + 1}", fontsize=14)
        page.insert_text((72, 130), "Second line of ordinary body text here.", fontsize=11)
    doc.save(str(path))
    doc.close()
    return path


OUTLINED_BAND = (0, 255, 595, 588)   # x0, y0, x1, y1 in points, from the top


def outlined_band_pdf(directory: Path, name: str = "band.pdf") -> Path:
    """A text page with a dark band filled and then outlined by two separate
    operators, each under its own clip, as PowerPoint writes it: MuPDF lists
    this as one "fs" drawing, and as "f", clip, "s" in its extended list."""
    import fitz
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Project description in ordinary body text.", fontsize=14)
    page.insert_text((72, 700), "Study via case: a second paragraph of text.", fontsize=14)
    x0, y0, x1, y1 = OUTLINED_BAND
    band = f"{x0} {842 - y1} {x1 - x0} {y1 - y0} re"
    clip = "q 0 0 595 842 re W* n"
    paint = (f"{clip} 0.02 0.04 0.27 rg {band} f* Q "
             f"{clip} 0.75 w 0.02 0.04 0.27 RG {band} S Q\n").encode()
    xref = page.get_contents()[0]
    doc.update_stream(xref, paint + doc.xref_stream(xref))
    doc.save(str(path))
    doc.close()
    return path


OVAL_PHOTO = (380, 90, 520, 230)   # x0, y0, x1, y1 in points, from the top


def oval_photo_pdf(directory: Path, name: str = "avatar.pdf") -> Path:
    """A text page with a photo cropped by a circle, an avatar."""
    import io

    import fitz
    from PIL import Image
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Speaker: a short biography in body text.", fontsize=14)
    page.insert_text((72, 300), "Second paragraph of ordinary body text.", fontsize=14)
    photo = io.BytesIO()
    Image.linear_gradient("L").convert("RGB").resize((140, 140)).save(photo, "JPEG")
    page.insert_image(fitz.Rect(*OVAL_PHOTO), stream=photo.getvalue())
    x0, y0, x1, y1 = OVAL_PHOTO
    cx, cy, r, k = (x0 + x1) / 2, 842 - (y0 + y1) / 2, (x1 - x0) / 2, 0.5523 * (x1 - x0) / 2
    circle = (f"{cx + r} {cy} m {cx + r} {cy + k} {cx + k} {cy + r} {cx} {cy + r} c "
              f"{cx - k} {cy + r} {cx - r} {cy + k} {cx - r} {cy} c "
              f"{cx - r} {cy - k} {cx - k} {cy - r} {cx} {cy - r} c "
              f"{cx + k} {cy - r} {cx + r} {cy - k} {cx + r} {cy} c W n\n")
    xref = next(x for x in page.get_contents() if b" Do" in doc.xref_stream(x))
    doc.update_stream(xref, b"q " + circle.encode() + doc.xref_stream(xref) + b"\nQ")
    doc.save(str(path))
    doc.close()
    return path


def text_image(directory: Path, name: str = "scan.png", word: str = OCR_WORD) -> Path:
    from PIL import Image, ImageDraw
    path = directory / name
    img = Image.new("RGB", (900, 260), "white")
    ImageDraw.Draw(img).text((60, 80), f"{word} 2024", fill="black", font=_font())
    img.save(path)
    return path


def scanned_pdf(directory: Path, name: str = "scan.pdf", word: str = OCR_WORD) -> Path:
    """A PDF page that is only a picture of text (no text layer)."""
    import fitz
    png = text_image(directory, name + ".png", word)
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(fitz.Rect(40, 60, 555, 210), filename=str(png))
    doc.save(str(path))
    doc.close()
    png.unlink()
    return path


# A full scanned page of English prose. OCR picks the language order from the
# letters it sees (app.ocr._choose_ocr_lang_order) only once a page has 200+
# letters; a lone short word like "INVOICE" can come out in look-alike
# Cyrillic when Ukrainian is installed and tried first.
SCANNED_PAGE_LINES = [
    f"{OCR_WORD} 2024",
    "The supplier delivered the goods on time and",
    "the customer paid the full amount in cash.",
    "Please keep this document for your records,",
    "it confirms payment for services rendered.",
    "The supplier delivered the goods on time and",
    "the customer paid the full amount in cash.",
    "Please keep this document for your records,",
    "it confirms payment for services rendered.",
]


# What a Canva export with a broken Cyrillic font gives as text: only the low
# byte of each letter survives ("Бренд-менеджмент" -> "\x11@5=4-<5=546<5=B").
GARBLED_LINE = "\x11@5=4-<5=546<5=B PR B0 \x1a><C=V:0FVW"
CLEAN_LINE = "Clean heading here"


SCREENSHOT_LINE = "Caption inside photo"
OVERLAY_LINE = "Overlay title"


def _outlined_lines(lines, width, height, size, color=(0, 0, 0)):
    """A one-page PDF with the lines drawn as vector outlines and no text,
    as Canva draws letters whose font it exported without a Unicode map."""
    import fitz
    src = fitz.open()
    page = src.new_page(width=width, height=height)
    for i, line in enumerate(lines):
        page.insert_text((35, 50 + i * 60), line, fontsize=size, color=color)
    svg = page.get_svg_image(text_as_path=True)
    return fitz.open(stream=fitz.open("svg", svg.encode()).convert_to_pdf(), filetype="pdf")


def garbled_text_pdf(directory: Path, name: str = "garbled.pdf") -> Path:
    """A 16:9 page like the damaged Canva deck: the readable words are vector
    outlines with a garbled text line over them, plus one line of normal
    text and a dark photo with a caption in it (text that belongs to the
    photo) under a white outlined title (text the slide puts on the photo)."""
    import fitz
    from PIL import Image, ImageDraw
    png = directory / (name + ".png")
    img = Image.new("RGB", (900, 600), (30, 50, 80))
    ImageDraw.Draw(img).text((40, 410), SCREENSHOT_LINE, fill=(230, 230, 230), font=_font())
    img.save(png)
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=1440, height=810)
    page.show_pdf_page(fitz.Rect(100, 150, 1100, 750), _outlined_lines(SCANNED_PAGE_LINES, 1000, 600, 36), 0)
    page.insert_image(fitz.Rect(1110, 540, 1410, 740), filename=str(png))
    page.show_pdf_page(fitz.Rect(1110, 545, 1410, 605), _outlined_lines([OVERLAY_LINE], 300, 60, 36, (1, 1, 1)), 0)
    page.insert_text((100, 80), CLEAN_LINE, fontsize=30)
    # a mark over the clean line that OCR cannot read as letters
    page.draw_rect(fitz.Rect(120, 62, 132, 76), color=None, fill=(0, 0, 0))
    # invisible: a viewer shows the right letters, only the text layer is wrong
    page.insert_text((100, 130), GARBLED_LINE, fontsize=30, render_mode=3)
    doc.save(str(path))
    doc.close()
    png.unlink()
    return path


def scanned_page_pdf(directory: Path, name: str = "page_scan.pdf") -> Path:
    """A PDF page that is only a picture of a full page of English text."""
    import fitz
    from PIL import Image, ImageDraw
    png = directory / (name + ".png")
    img = Image.new("RGB", (1960, 2774), "white")      # the A4 sheet, text block at the top
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(SCANNED_PAGE_LINES):
        draw.text((190, 200 + i * 120), line, fill="black", font=_font())
    img.save(png)
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    # a scanner gives the whole sheet: the text block with white margins
    page.insert_image(page.rect, filename=str(png))
    doc.save(str(path))
    doc.close()
    png.unlink()
    return path


CANVA_TITLE = "БРЕНД МЕНЕДЖМЕНТ"
CANVA_LATIN_LINE = "CASE для журналістів з різних міст"
CANVA_BOLD_NAME = "Марія Пальчук"


def canva_scan_pdf(directory: Path, name: str = "canva_scan.pdf") -> Path:
    """A 16:9 slide that is only a picture, coloured like the Canva decks:
    a teal border, a white card, a big orange title, and Ukrainian body text
    with an English word. The orange is as bright as the teal in grey, so
    Tesseract's own binarisation loses the title."""
    import fitz
    from PIL import Image, ImageDraw, ImageFont
    png = directory / (name + ".png")
    img = Image.new("RGB", (2880, 1620), (77, 168, 176))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((120, 120, 2760, 1500), 40, fill="white")
    draw.text((240, 400), CANVA_TITLE, font=ImageFont.truetype(DEJAVU_BOLD, 180), fill=(255, 133, 51))
    body = ImageFont.truetype(DEJAVU, 56)
    draw.text((240, 1100), CANVA_LATIN_LINE, font=body, fill="black")
    draw.text((240, 1250), "Спікер ", font=body, fill="black")
    draw.text((240 + draw.textlength("Спікер ", font=body), 1250), CANVA_BOLD_NAME,
              font=ImageFont.truetype(DEJAVU_BOLD, 56), fill="black")
    img.save(png)
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=1440, height=810)
    page.insert_image(page.rect, filename=str(png))
    doc.save(str(path))
    doc.close()
    png.unlink()
    return path


def _weightless(font_path: str) -> bytes:
    """The font file with every mark of its weight cleared (head.macStyle,
    OS/2 usWeightClass and fsSelection): a viewer draws it as it is, but
    nothing says it is bold, as with Canva's unnamed Type3 fonts."""
    import struct
    data = bytearray(Path(font_path).read_bytes())
    count = struct.unpack(">H", data[4:6])[0]
    tables = {bytes(data[12 + 16 * i:16 + 16 * i]): struct.unpack(">I", data[20 + 16 * i:24 + 16 * i])[0]
              for i in range(count)}
    struct.pack_into(">H", data, tables[b"head"] + 44, 0)
    struct.pack_into(">H", data, tables[b"OS/2"] + 4, 400)
    struct.pack_into(">H", data, tables[b"OS/2"] + 62, 0x40)
    return bytes(data)


def _unname_fonts(doc, page) -> None:
    """Every font of the page renamed "Unnamed-T3", as Canva exports them."""
    import re
    for xref, *_ in page.get_fonts():
        doc.xref_set_key(xref, "BaseFont", "/Unnamed-T3")
        descendant = int(re.search(r"\d+", doc.xref_get_key(xref, "DescendantFonts")[1]).group())
        doc.xref_set_key(descendant, "BaseFont", "/Unnamed-T3")
        descriptor = int(re.search(r"\d+", doc.xref_get_key(descendant, "FontDescriptor")[1]).group())
        doc.xref_set_key(descriptor, "FontName", "/Unnamed-T3")
        doc.xref_set_key(descriptor, "Flags", "32")


def unnamed_font_pdf(directory: Path, name: str = "unnamed_font.pdf") -> Path:
    """A 16:9 page like Canva's "Урок 1": "Спікер" regular and "Марія
    Пальчук" bold in one text span, both fonts called "Unnamed-T3" and
    neither marked bold anywhere."""
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=1440, height=810)
    page.insert_font(fontname="F1", fontbuffer=_weightless(DEJAVU))
    page.insert_font(fontname="F2", fontbuffer=_weightless(DEJAVU_BOLD))
    page.insert_text((100, 200), "Спікер ", fontsize=40, fontname="F1")
    x = 100 + fitz.Font(fontfile=DEJAVU).text_length("Спікер ", fontsize=40)
    page.insert_text((x, 200), CANVA_BOLD_NAME, fontsize=40, fontname="F2")
    _unname_fonts(doc, page)
    path = directory / name
    doc.save(str(path))
    doc.close()
    return path


LESSON_TITLE = "БРЕНД-МЕНЕДЖМЕНТ"
LESSON_HIDDEN = "Марія Пальчук"          # a template's leftover, covered by the background
LESSON_SPEAKER = "Оленка Сергієнко"
LESSON_BLOCK = (110, 250, 410, 350)       # orange block with its narrow bold text inside
LESSON_BLOCK_TEXT = "Стратегічне планування"
LESSON_LOGO = (101, 106, 229, 124)        # six dots close together: one logo
LESSON_PHOTO = (900, 250, 1230, 600)
LESSON_LINE = (110, 690, 310, 705)        # a dark bar under the text
LESSON_ICON = (700, 380, 760, 430)         # an icon right in the middle of the slide
LESSON_BADGE = ((1380, 90), 70)            # a grey circle on the card's corner (centre, radius)
LESSON_PHONES = [(100, 120, 400, 690), (570, 120, 870, 690), (1040, 120, 1340, 690)]
LESSON_PHONE_TEXT = "Followers"
LESSON_LIST = ["Довіра. Інфлюенсери мають довіру", "своєї аудиторії, що робить", "рекламу менш нав'язливою.",
               "Охоплення та сегментація.", "Автентичність контенту,", "який виглядає природно.",
               "Креатив. Отримання якісного", "контенту від професіонала."]     # one block of eight lines
LESSON_BIG_SHOT = (81, 123, 1359, 686)   # a browser screenshot over 60% of a slide
LESSON_CAPTION = "Маркетинг"              # under a picture cropped above it (slide 5 of Lesson 1)
LESSON_PANEL = (729, -12, 1466, 843)      # a teal panel over half the slide
LESSON_SIDE_PHOTO = (34, 540, 722, 790)  # a photo 7 pt from the panel
LESSON_SPACED = "та лояльною аудиторією"   # its space alone is underlined (a stray Canva underline)
LESSON_URL = ["https://docs.google.com/sprea", "dsheets/d/12CcHx2U0TgeUTgh", "hHU/edit?usp=sharing"]


def _png(img) -> bytes:
    import io
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def canva_lesson_pdf(directory: Path, name: str = "lesson.pdf") -> Path:
    """Three 16:9 slides built the way Canva exports a lesson deck (fonts
    "Unnamed-T3"):
    1. a teal textured background image over a leftover name, a white card,
       a logo of small vector dots, a photo, a dark bar, an orange block with
       narrow bold text, a title and the speaker's name;
    2. no text at all: three phone screenshots (with words in the pixels);
    3. a link in several lines, underlined;
    4. no text: one big browser screenshot and a logo;
    5. no text: a teal panel over the right half with dots, a photo next to it."""
    import random

    import fitz
    from PIL import Image, ImageDraw
    rnd = random.Random(7)
    doc = fitz.open()

    page = doc.new_page(width=1440, height=810)
    page.insert_font(fontname="F1", fontbuffer=_weightless(DEJAVU))
    page.insert_font(fontname="F2", fontbuffer=_weightless(DEJAVU_BOLD))
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    page.insert_text((1000, 760), LESSON_HIDDEN, fontsize=28, fontname="F1")
    texture = Image.new("RGB", (720, 405), (77, 168, 176))
    for _ in range(4000):
        x, y = rnd.randrange(720), rnd.randrange(405)
        texture.putpixel((x, y), (70 + rnd.randrange(20), 160 + rnd.randrange(20), 170 + rnd.randrange(15)))
    page.insert_image(page.rect, stream=_png(texture))
    page.draw_rect(fitz.Rect(81, 72, 1395, 738), color=None, fill=(1, 1, 1), radius=0.03)
    for i in range(6):
        page.draw_circle((110 + i * 22, 115), 9, color=None, fill=(0.05, 0.05, 0.05))
    photo = Image.new("RGB", (330, 350))
    ImageDraw.Draw(photo).rectangle((0, 0, 330, 175), fill=(230, 40, 90))
    ImageDraw.Draw(photo).ellipse((80, 120, 250, 300), fill=(200, 140, 60))
    page.insert_image(fitz.Rect(*LESSON_PHOTO), stream=_png(photo))
    page.draw_rect(fitz.Rect(*LESSON_LINE), color=None, fill=(0.03, 0.31, 0.35))
    page.draw_oval(fitz.Rect(*LESSON_ICON), color=None, fill=(0.9, 0.2, 0.4))
    page.draw_circle(LESSON_BADGE[0], LESSON_BADGE[1], color=None, fill=(0.87, 0.85, 0.83))
    page.draw_rect(fitz.Rect(*LESSON_BLOCK), color=None, fill=(1, 0.45, 0.12), radius=0.2)
    # a narrow font, as Canva's: drawn compressed, it is narrower than Arial Bold
    page.insert_text((125, 310), LESSON_BLOCK_TEXT, fontsize=28, fontname="F2",
                     morph=(fitz.Point(125, 310), fitz.Matrix(0.7, 1.15)))
    page.insert_text((194, 480), LESSON_TITLE, fontsize=60, fontname="F2")
    page.insert_text((500, 420), "\n".join(LESSON_LIST), fontsize=24, fontname="F1")
    page.insert_text((1000, 690), LESSON_SPEAKER, fontsize=28, fontname="F1")
    # the template's name drawn again, visible this time (Lesson 1 has both)
    page.insert_text((1000, 760), LESSON_HIDDEN, fontsize=28, fontname="F1")
    # Canva ends a slide with invisible fills over the card (opacity 0)
    page.draw_rect(fitz.Rect(81, 72, 1395, 738), color=None, fill=(1, 1, 1), fill_opacity=0)
    _unname_fonts(doc, page)

    page = doc.new_page(width=1440, height=810)
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    # a phone frame: a square picture, wider than the screen, cropped in Canva
    # to the phone; uncropped it overlaps the next screenshot
    frame = Image.new("RGBA", (600, 600), (0, 0, 0, 0))
    ImageDraw.Draw(frame).rounded_rectangle((140, 6, 460, 594), 40, outline=(20, 20, 20, 255), width=14)
    for box in LESSON_PHONES:
        shot = Image.new("RGB", (300, 570), (245, 245, 245))
        ImageDraw.Draw(shot).text((30, 60), LESSON_PHONE_TEXT, fill="black", font=_font())
        ImageDraw.Draw(shot).text((30, 160), "2 024", fill="black", font=_font())
        page.insert_image(fitz.Rect(*box), stream=_png(shot))
    framed = fitz.open()
    framed.new_page(width=600, height=600).insert_image(fitz.Rect(0, 0, 600, 600), stream=_png(frame))
    for x0, y0, x1, y1 in LESSON_PHONES:
        mid, half = (x0 + x1) / 2, (y1 - y0 + 12) / 2 * 1.3
        place = fitz.Rect(mid - half, y0 - 6, mid + half, y1 + 6)
        k = 600 / place.width                                     # crop in the frame's own points
        crop = fitz.Rect((x0 - 12 - place.x0) * k, 0, (x1 + 12 - place.x0) * k, 600)
        page.show_pdf_page(fitz.Rect(x0 - 12, place.y0, x1 + 12, place.y1), framed, 0, clip=crop)

    page = doc.new_page(width=1440, height=810)
    page.insert_font(fontname="F1", fontbuffer=_weightless(DEJAVU))
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    page.insert_text((575, 120), "Шаблон списку блогерів:", fontsize=35, fontname="F1")
    page.insert_text((60, 700), LESSON_SPACED, fontsize=30, fontname="F1")
    dejavu = fitz.Font(fontfile=DEJAVU)
    gap = dejavu.text_length("та лояльною", fontsize=30)
    page.draw_rect(fitz.Rect(60 + gap, 704, 60 + gap + dejavu.text_length(" ", fontsize=30), 706),
                   color=None, fill=(0, 0, 0))
    for i, line in enumerate(LESSON_URL):
        y = 200 + i * 42
        page.insert_text((575, y), line, fontsize=35, fontname="F1", color=(0, 0.59, 0.65))
        width = fitz.Font(fontfile=DEJAVU).text_length(line, fontsize=35)
        page.draw_rect(fitz.Rect(575, y + 4, 575 + width, y + 6.5), color=None, fill=(0, 0.59, 0.65))
    _unname_fonts(doc, page)

    page = doc.new_page(width=1440, height=810)
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    shot = Image.new("RGB", (640, 282), (250, 250, 250))
    ImageDraw.Draw(shot).rectangle((20, 30, 420, 240), fill=(40, 60, 90))
    ImageDraw.Draw(shot).text((440, 40), "Views", fill="black", font=_font())
    page.insert_image(fitz.Rect(*LESSON_BIG_SHOT), stream=_png(shot))
    for i in range(6):
        page.draw_circle((1270 + i * 22, 760), 9, color=None, fill=(0.05, 0.05, 0.05))

    page = doc.new_page(width=1440, height=810)
    page.insert_font(fontname="F1", fontbuffer=_weightless(DEJAVU))
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    page.insert_text((40, 400), LESSON_CAPTION, fontsize=30, fontname="F1")
    # a tall picture cropped to its top part: its frame covers the caption,
    # its visible part does not
    tall = fitz.open()
    tall.new_page(width=344, height=400).insert_image(fitz.Rect(0, 0, 344, 400),
                                                      stream=_png(Image.new("RGB", (344, 400), (200, 40, 40))))
    page.show_pdf_page(fitz.Rect(34, 20, 378, 420), tall, 0, clip=fitz.Rect(0, 0, 344, 200))
    page.draw_rect(fitz.Rect(*LESSON_PANEL), color=None, fill=(0.22, 0.51, 0.56))
    for i in range(5):
        page.draw_circle((800, 115 + i * 66), 10, color=None, fill=(1, 1, 1))
    side = Image.new("RGB", (344, 125), (200, 160, 120))
    ImageDraw.Draw(side).ellipse((60, 10, 280, 115), fill=(90, 60, 40))
    page.insert_image(fitz.Rect(*LESSON_SIDE_PHOTO), stream=_png(side))

    path = directory / name
    doc.save(str(path))
    doc.close()
    return path


DEJAVU_SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
DEJAVU_SERIF_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
DEJAVU_SERIF_ITALIC = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf"
# Slide 1 of notebook_slides_pdf, in points of its 1376 x 768 pages
NOTE_TITLE = "Розробка бізнес-моделі"            # bold serif, red
NOTE_LOGO = (40, 30, 130, 120)                  # four black diamonds
NOTE_ICON = (1230, 40, 1320, 130)               # a target: three rings
NOTE_RULE = (40, 220, 900, 224)                 # a thin red line under the title
NOTE_BOX = (700, 590, 1320, 720)                # an orange box with regular serif text
NOTE_BOX_TEXT = "Підготував студент групи"
NOTE_ITALIC = "Саме на цій групі перевіряються гіпотези"   # serif italic, under the table
NOTE_TABLE = (40, 290, 1320, 530)               # three columns, a header row
NOTE_COLUMNS = (40, 470, 900, 1320)             # x of the table's vertical lines
NOTE_HEADER = ["Проблема клієнта", "Альтернативи", "Недоліки"]           # bold serif
NOTE_CELLS = ["Незручність і витрати", "Цифрові необанки", "Обмежена мережа"]  # regular serif
# Slide 2: the same in a sans font
NOTE_SANS_TITLE = "Канали комунікації"           # bold sans
NOTE_SANS_BODY = "Цифрова молодь та фахівці"      # regular sans
NOTE_HYPHENED = "Схема бізнес-моделі"              # bold sans; Tesseract is only 81% sure of its second word
NOTE_ARROW = (600, 400, 680, 520)                # a red chevron
NOTE_BUTTON = (900, 400, 1200, 460)              # an orange button with white text
NOTE_BUTTON_TEXT = "КОНФЕРЕНЦІЇ"


def notebook_slides_pdf(directory: Path, name: str = "notebook.pdf") -> Path:
    """Two 16:9 slides that are only pictures, as NotebookLM / Gemini export
    them: a white page, nothing like Canva's colours or fonts.
    1. A serif deck: a logo of diamonds, a bold red title over a thin rule, a
       target icon, a table with vertical lines whose cells' text comes
       within a few points of the next cell's, an orange box with text.
    2. A sans deck: a bold title, regular text, a red chevron, an orange
       button with white bold text on the white page."""
    import fitz
    from PIL import Image, ImageDraw, ImageFont
    k = 2                                       # pixels per point
    doc = fitz.open()

    def font(path, pt):
        return ImageFont.truetype(path, pt * k)

    def put(img):
        page = doc.new_page(width=1376, height=768)
        page.insert_image(page.rect, stream=_png(img))

    img = Image.new("RGB", (1376 * k, 768 * k), "white")
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = NOTE_LOGO
    half = (x1 - x0) / 4
    for cx, cy in ((x0 + half, y0 + half), (x1 - half, y0 + half), (x0 + half, y1 - half), (x1 - half, y1 - half)):
        d.polygon([(k * (cx - half), k * cy), (k * cx, k * (cy - half)), (k * (cx + half), k * cy),
                   (k * cx, k * (cy + half))], fill="black")
    d.text((k * 40, k * 140), NOTE_TITLE, font=font(DEJAVU_SERIF_BOLD, 44), fill=(170, 11, 10))
    d.rectangle([k * v for v in NOTE_RULE], fill=(170, 11, 10))
    x0, y0, x1, y1 = NOTE_ICON
    for n, r in enumerate((45, 30, 15)):
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        d.ellipse([k * (cx - r), k * (cy - r), k * (cx + r), k * (cy + r)],
                  fill=(170, 11, 10) if n % 2 == 0 else "white")
    x0, y0, x1, y1 = NOTE_TABLE
    d.rectangle([k * x0, k * y0, k * x1, k * y1], outline="black", width=2 * k)
    d.rectangle([k * x0, k * 370, k * x1, k * 372], fill="black")
    for x in NOTE_COLUMNS[1:-1]:
        d.rectangle([k * x, k * y0, k * (x + 2), k * y1], fill="black")
    for n, (head, cell) in enumerate(zip(NOTE_HEADER, NOTE_CELLS)):
        d.text((k * (NOTE_COLUMNS[n] + 10), k * 315), head, font=font(DEJAVU_SERIF_BOLD, 26), fill="black")
        body = font(DEJAVU_SERIF, 26)
        x = NOTE_COLUMNS[n] + 10
        if n == 0:          # the first cell's text ends 8 pt before the line
            x = NOTE_COLUMNS[1] - 8 - d.textlength(cell, font=body) / k
        d.text((k * x, k * 420), cell, font=body, fill="black")
    d.text((k * 40, k * 545), NOTE_ITALIC, font=font(DEJAVU_SERIF_ITALIC, 24), fill="black")
    d.rectangle([k * v for v in NOTE_BOX], fill=(250, 220, 195))
    d.text((k * (NOTE_BOX[0] + 30), k * (NOTE_BOX[1] + 45)), NOTE_BOX_TEXT, font=font(DEJAVU_SERIF, 26), fill="black")
    put(img)

    img = Image.new("RGB", (1376 * k, 768 * k), "white")
    d = ImageDraw.Draw(img)
    d.text((k * 40, k * 60), NOTE_SANS_TITLE, font=font(DEJAVU_BOLD, 44), fill="black")
    d.text((k * 40, k * 220), NOTE_SANS_BODY, font=font(DEJAVU, 28), fill="black")
    d.text((k * 40, k * 120), NOTE_HYPHENED, font=font(DEJAVU_BOLD, 44), fill="black")
    x0, y0, x1, y1 = NOTE_ARROW
    d.polygon([(k * x0, k * y0), (k * (x0 + 30), k * y0), (k * x1, k * (y0 + y1) / 2),
               (k * (x0 + 30), k * y1), (k * x0, k * y1), (k * (x1 - 30), k * (y0 + y1) / 2)], fill=(200, 16, 46))
    d.rounded_rectangle([k * v for v in NOTE_BUTTON], radius=8 * k, fill=(253, 135, 53))
    d.text((k * (NOTE_BUTTON[0] + 40), k * (NOTE_BUTTON[1] + 14)), NOTE_BUTTON_TEXT, font=font(DEJAVU_BOLD, 26),
           fill="white")
    put(img)

    path = directory / name
    doc.save(str(path))
    doc.close()
    return path


def background_pdf(directory: Path, name: str = "background.pdf") -> Path:
    """A page covered by a picture with a line of real text on top."""
    import fitz
    from PIL import Image
    png = directory / (name + ".png")
    Image.new("RGB", (595, 842), (230, 240, 255)).save(png)
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, filename=str(png))
    page.insert_text((72, 100), "Text over a background picture", fontsize=14)
    doc.save(str(path))
    doc.close()
    png.unlink()
    return path


def docx(directory: Path, name: str = "doc.docx", text: str = DOCX_TEXT) -> Path:
    from docx import Document
    path = directory / name
    d = Document()
    d.add_heading("Document heading", level=1)
    d.add_paragraph(text)
    d.save(str(path))
    return path


def pptx(directory: Path, name: str = "deck.pptx", title: str = PPTX_TITLE) -> Path:
    from pptx import Presentation
    path = directory / name
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = title
    slide.placeholders[1].text = "Bullet point body"
    prs.save(str(path))
    return path


def epub(directory: Path, name: str = "book.epub", title: str = EPUB_TITLE, text: str = EPUB_TEXT,
         footnote: str | None = None) -> Path:
    """Minimal valid EPUB 2 built by hand (no pandoc involved). With
    ``footnote`` the chapter gets a [1] reference and a "Notes" section."""
    path = directory / name
    container = (
        '<?xml version="1.0"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        "</rootfiles></container>"
    )
    opf = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:title>Test Book {title}</dc:title><dc:creator>Test Author</dc:creator>"
        '<dc:language>en</dc:language><dc:identifier id="id">urn:uuid:12345</dc:identifier>'
        "</metadata>"
        '<manifest><item id="ch1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/></manifest>'
        '<spine toc="ncx"><itemref idref="ch1"/></spine></package>'
    )
    ncx = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
        '<head><meta name="dtb:uid" content="urn:uuid:12345"/></head>'
        f"<docTitle><text>{title}</text></docTitle>"
        '<navMap><navPoint id="n1" playOrder="1"><navLabel><text>'
        f'{title}</text></navLabel><content src="ch1.xhtml"/></navPoint></navMap></ncx>'
    )
    chapter = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>c</title></head>'
        f"<body><h1>{title}</h1><p>{text}"
        + (f'<a href="#n1" id="r1">[1]</a></p><h2>Notes</h2><p id="n1">1. {footnote}</p>' if footnote else "</p>")
        + "</body></html>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        z.writestr("META-INF/container.xml", container)
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/toc.ncx", ncx)
        z.writestr("OEBPS/ch1.xhtml", chapter)
    return path


def fb2(directory: Path, name: str = "book.fb2", title: str | None = FB2_TITLE, text: str = FB2_TEXT,
        first: str | None = FB2_AUTHOR_FIRST, last: str | None = FB2_AUTHOR_LAST) -> Path:
    path = directory / name
    author = (f"<first-name>{first}</first-name>" if first else "") + (f"<last-name>{last}</last-name>" if last else "")
    book_title = f"<book-title>{title}</book-title>" if title else ""
    path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" '
        'xmlns:l="http://www.w3.org/1999/xlink">'
        "<description><title-info><genre>prose</genre>"
        f"<author>{author}</author>"
        f"{book_title}<lang>en</lang></title-info></description>"
        f"<body><section><title><p>Part One</p></title><p>{text}</p></section></body>"
        "</FictionBook>\n",
        encoding="utf-8",
    )
    return path


def html(directory: Path, name: str = "page.html", text: str = HTML_TEXT) -> Path:
    path = directory / name
    path.write_text(
        "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Page</title></head>"
        f"<body><div><h1>Page heading</h1><p>{text}</p></div></body></html>",
        encoding="utf-8",
    )
    return path


def telegram_html(directory: Path, name: str = "messages.html", message: str = TELEGRAM_MESSAGE) -> Path:
    path = directory / name
    path.write_text(
        "<!DOCTYPE html><html><head><meta charset='utf-8'></head><body>"
        '<div class="page_wrap"><div class="page_header"><div class="content">'
        f'<div class="text bold">{TELEGRAM_CHAT}</div></div></div>'
        '<div class="page_body chat_page"><div class="history">'
        '<div class="message service" id="message-1"><div class="body details">12 March 2024</div></div>'
        '<div class="message default clearfix" id="message2"><div class="body">'
        '<div class="pull_right date details" title="12.03.2024 10:00:00">10:00</div>'
        f'<div class="from_name">{TELEGRAM_AUTHOR}</div>'
        f'<div class="text">{message}</div></div></div>'
        "</div></div></div></body></html>",
        encoding="utf-8",
    )
    return path


def markdown(directory: Path, name: str = "notes.md", text: str = "Markdown body text") -> Path:
    path = directory / name
    path.write_text(f"# Notes heading\n\n{text} with **bold** word.\n\n- item one\n- item two\n",
                    encoding="utf-8")
    return path


def txt(directory: Path, name: str = "plain.txt", text: str = CYRILLIC_TEXT, encoding: str = "utf-8") -> Path:
    path = directory / name
    path.write_bytes(text.encode(encoding))
    return path


def txt_document(directory: Path, name: str = "doc.txt") -> Path:
    """Plain text with a heading and a list, to exercise TXT -> MD structure detection."""
    path = directory / name
    path.write_text("INTRODUCTION\n\nThis is the first paragraph of the text.\n\n"
                    "- first item\n- second item\n", encoding="utf-8")
    return path


def azw3_renamed_epub(directory: Path, name: str = "book.azw3") -> Path:
    """An EPUB saved with the .azw3 extension (handled by the 'copy' engine)."""
    src = epub(directory, name + ".epub")
    path = directory / name
    shutil.move(src, path)
    return path


def azw3_drm(directory: Path, name: str = "drm.azw3") -> Path:
    path = directory / name
    path.write_bytes(b"\xeaDRMION" + b"\x00" * 200)
    return path


def mobi(directory: Path, name: str = "book.mobi") -> Path:
    """A real MOBI book, built from the EPUB fixture by Calibre."""
    src = epub(directory, name + ".epub")
    path = directory / name
    subprocess.run(["ebook-convert", str(src), str(path)], check=True, capture_output=True, timeout=300)
    src.unlink()
    return path


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                   check=True, capture_output=True, timeout=120)


def mp4(directory: Path, name: str = "clip.mp4") -> Path:
    path = directory / name
    _ffmpeg("-f", "lavfi", "-i", "testsrc=size=64x48:rate=10:duration=1",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:v", "mpeg4", "-c:a", "aac", "-shortest", str(path))
    return path


def m4a(directory: Path, name: str = "song.m4a") -> Path:
    """One second of AAC audio in an MPEG-4 audio container."""
    path = directory / name
    _ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac", str(path))
    return path


def ts(directory: Path, name: str = "recording.ts", audio: bool = True, video: bool = True,
       vcodec: str = "mpeg2video", acodec: str = "mp2", pix_fmt: str = "yuv420p") -> Path:
    """MPEG transport stream. By default as an older TV recording makes it
    (MPEG-2 video, MP2 audio); IPTV is usually vcodec="libx264", acodec="aac"."""
    path = directory / name
    args: list[str] = []
    if video:
        args += ["-f", "lavfi", "-i", "testsrc=size=64x48:rate=25:duration=1"]
    if audio:
        args += ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    if video:
        # the test pattern is RGB; without -pix_fmt x264 would make 4:4:4,
        # while real recordings are 4:2:0
        args += ["-c:v", vcodec, "-pix_fmt", pix_fmt]
    if audio:
        args += ["-c:a", acodec]
    _ffmpeg(*args, "-shortest", "-f", "mpegts", str(path))
    return path


def webm(directory: Path, name: str = "clip.webm", audio: bool = True, video: bool = True) -> Path:
    path = directory / name
    args: list[str] = []
    if video:
        args += ["-f", "lavfi", "-i", "testsrc=size=64x48:rate=10:duration=1"]
    if audio:
        args += ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    if video:
        args += ["-c:v", "libvpx"]
    if audio:
        args += ["-c:a", "libvorbis"]
    _ffmpeg(*args, "-shortest", str(path))
    return path


def zip_members(data: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return z.namelist()


def zip_read(data: bytes, member: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return z.read(member).decode("utf-8", "replace")


def docx_rich(directory: Path, name: str = "rich.docx", without_pages: bool = False) -> Path:
    """DOCX with a two-run paragraph, a table and a picture. ``without_pages``
    drops <Pages> from docProps/app.xml."""
    from docx import Document
    from PIL import Image
    png = directory / (name + ".png")
    Image.new("RGB", (40, 30), "red").save(png)
    path = directory / name
    d = Document()
    p = d.add_paragraph("Hello ")
    p.add_run("world")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "cell one"
    t.cell(0, 1).text = "cell two"
    d.add_picture(str(png))
    d.save(str(path))
    png.unlink()
    if without_pages:
        import re
        src = path.read_bytes()
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(src)) as zin, zipfile.ZipFile(out, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "docProps/app.xml":
                    data = re.sub(rb"<Pages>\d+</Pages>", b"", data)
                zout.writestr(item, data)
        path.write_bytes(out.getvalue())
    return path


def workbook(directory: Path, name: str, sheets: dict[str, list[list]]) -> Path:
    """An .xlsx with the given sheets in order: {title: rows}."""
    from openpyxl import Workbook
    path = directory / name
    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for row in rows:
            ws.append(row)
    wb.save(str(path))
    return path


def styled_workbook(directory: Path, name: str = "styled.xlsx") -> Path:
    """One sheet "Report" with what a table is more than its values:
    a bold red header on yellow, a money format, a wide column, a tall row,
    a merged title, frozen panes, a hidden column, a tab colour, a coloured
    empty cell, a link, a comment, a drop-down list, a conditional colour and
    a picture; and a hidden sheet "Notes" after it."""
    import io

    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    from PIL import Image
    path = directory / name
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws["A1"] = "Quarter report"
    ws.merge_cells("A1:C1")
    ws.append(["Item", "Price", "Note"])
    ws.append(["Tea", 12.5, "hidden note"])
    for cell in ws[2]:
        cell.font = Font(bold=True, color="FFFF0000")
        cell.fill = PatternFill("solid", fgColor="FFFFFF00")
    ws["B3"].number_format = '#,##0.00 "UAH"'
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["C"].hidden = True
    ws.row_dimensions[2].height = 40
    ws.freeze_panes = "A3"
    ws.sheet_properties.tabColor = "FF00B050"
    ws["E5"].fill = PatternFill("solid", fgColor="FF92D050")      # a coloured empty cell
    ws["A3"].hyperlink = "https://example.com/tea"
    ws["A3"].comment = Comment("Green tea", "Olena")
    choice = DataValidation(type="list", formula1='"yes,no"')
    choice.add("D3")
    ws.add_data_validation(choice)
    ws.conditional_formatting.add("B3:B10", CellIsRule(operator="greaterThan", formula=["10"],
                                                       fill=PatternFill("solid", bgColor="FFFFC7CE")))
    logo = io.BytesIO()
    Image.new("RGB", (40, 20), "navy").save(logo, "PNG")
    ws.add_image(XLImage(logo), "F2")
    notes = wb.create_sheet("Notes")
    notes["A1"] = "internal"
    notes.sheet_state = "hidden"
    wb.save(str(path))
    return path


def chart_workbook(directory: Path, name: str = "chart.xlsx", title: str = "Sheet1") -> Path:
    """One sheet with numbers in A1:A3 and a bar chart drawn from them."""
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    path = directory / name
    wb = Workbook()
    ws = wb.active
    ws.title = title
    for v in (3, 5, 8):
        ws.append([v])
    chart = BarChart()
    chart.add_data(Reference(ws, min_col=1, min_row=1, max_row=3))
    ws.add_chart(chart, "C2")
    wb.save(str(path))
    return path


WORD_LOOKS = {
    # a coursework report: Times 14, 1.5 lines, justified, indented, Word's defaults
    "report": {"font": "Times New Roman", "size": 14, "align": "both", "indent": 709,
               "spacing": 'w:after="0" w:line="360" w:lineRule="auto"',
               "default_ppr": '<w:spacing w:after="160" w:line="259" w:lineRule="auto"/>', "default_rpr": "",
               "theme_fonts": True, "header": None, "starts": "continuous",
               "margins": (850, 850, 850, 1417), "landscape": False, "compat": 15,
               "note": ("Report note", '<w:i/><w:sz w:val="32"/>'), "plain_cell_margin": 108},
    # a form: Arial 11, left, no first-line indent, narrow margins, landscape; Normal sets
    # only the line spacing: the space below is what Word assumes (none), the dark blue
    # and the left indent come from the form's defaults; saved in Word 2003 mode
    # (tables placed by the old rule); its defaults name no font
    "form": {"font": "Arial", "size": 11, "align": "left", "indent": 0,
             "spacing": 'w:line="276" w:lineRule="auto"', "default_ppr": '<w:ind w:left="360"/>',
             "default_rpr": '<w:b/><w:color w:val="1F3864"/>', "theme_fonts": False, "header": "Form header",
             "margins": (426, 851, 567, 992), "landscape": True, "compat": 11,
             "note": ("Form note", '<w:b/><w:color w:val="C00000"/><w:sz w:val="18"/>'), "plain_cell_margin": 400},
}


# what Word and LibreOffice write into a file kept in Word 2003 mode
OLD_WORD_FLAGS = ("<w:doNotBreakWrappedTables/><w:useNormalStyleForList/><w:doNotUseIndentAsNumberingTabStop/>"
                  "<w:useAltKinsokuLineBreakRules/><w:allowSpaceOfSameStyleInTable/><w:doNotSuppressIndentation/>"
                  "<w:doNotAutofitConstrainedTables/><w:autofitToFirstFixedWidthCell/><w:displayHangulFixedWidth/>"
                  "<w:splitPgBreakAndParaMark/><w:doNotVertAlignCellWithSp/><w:doNotBreakConstrainedForcedTable/>"
                  "<w:doNotVertAlignInTxbx/><w:useAnsiKerningPairs/><w:cachedColBalance/>")


def word_look(directory: Path, name: str, look: str, words: str, local_ids: bool = False) -> Path:
    """A .docx whose look lives where Word keeps it: the Normal style, the
    document defaults and the page setup, given by WORD_LOOKS[look]. Text:
    three long paragraphs made of words with a heading after the first, so wrapping, line
    spacing, indents and alignment show, a signature on the right and a table
    with wide cell margins. local_ids: style ids as a Ukrainian Word writes
    them (Normal is "a") and a style "Quote note" based on it."""
    from docx import Document
    from docx.enum.section import WD_ORIENT, WD_SECTION
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls, qn
    from docx.shared import Pt, Twips
    v = WORD_LOOKS[look]
    doc = Document()
    styles = doc.styles.element
    defaults = styles.find(qn("w:docDefaults"))
    p_default = defaults.find(qn("w:pPrDefault"))
    if p_default is not None:
        defaults.remove(p_default)
    defaults.append(parse_xml(f'<w:pPrDefault {nsdecls("w")}><w:pPr>{v["default_ppr"]}</w:pPr></w:pPrDefault>'))
    size = defaults.find(f'{qn("w:rPrDefault")}/{qn("w:rPr")}/{qn("w:sz")}')
    for extra in parse_xml(f'<w:rPr {nsdecls("w")}>{v["default_rpr"]}</w:rPr>'):
        size.addprevious(extra)
    fonts = defaults.find(f'{qn("w:rPrDefault")}/{qn("w:rPr")}/{qn("w:rFonts")}')
    if v["theme_fonts"]:        # as Word writes them
        for slot, theme in (("asciiTheme", "minorHAnsi"), ("hAnsiTheme", "minorHAnsi"),
                            ("eastAsiaTheme", "minorHAnsi"), ("cstheme", "minorBidi")):
            fonts.set(qn("w:" + slot), theme)
    else:                       # LibreOffice files often name no default font
        fonts.getparent().remove(fonts)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = v["font"], Pt(v["size"])
    normal.element.rPr.rFonts.set(qn("w:cs"), v["font"])
    normal.element.get_or_add_pPr().append(parse_xml(f'<w:spacing {nsdecls("w")} {v["spacing"]}/>'))
    normal.paragraph_format.first_line_indent = Twips(v["indent"])
    normal.element.pPr.append(parse_xml(f'<w:jc {nsdecls("w")} w:val="{v["align"]}"/>'))
    section = doc.sections[0]
    if v["landscape"]:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
    section.top_margin, section.right_margin, section.bottom_margin, section.left_margin = map(Twips, v["margins"])
    if v.get("starts") == "continuous":      # how its only section starts says nothing alone
        section.start_type = WD_SECTION.CONTINUOUS
    if v.get("header"):
        section.header.paragraphs[0].text = v["header"]
    settings = doc.settings.element
    for compat in settings.findall(qn("w:compat")):
        settings.remove(compat)
    flags = OLD_WORD_FLAGS if v["compat"] < 15 else ""
    settings.append(parse_xml(f'<w:compat {nsdecls("w")}>{flags}<w:compatSetting w:name="compatibilityMode" '
                              f'w:uri="http://schemas.microsoft.com/office/word" w:val="{v["compat"]}"/></w:compat>'))
    for n in range(3):
        doc.add_paragraph(" ".join([f"{w}{n}" for w in words.split()] * 6))
        if n == 0:      # not first: space above a page's first line is a document-wide setting
            doc.add_heading(f"{words.split()[0].title()} section", level=1)
    signed = doc.add_paragraph(f"AVAWAY Today: {words.split()[1]}")
    signed.paragraph_format.left_indent = Twips(5670)
    signed._p.pPr.append(parse_xml(f'<w:jc {nsdecls("w")} w:val="right"/>'))
    table = doc.add_table(rows=2, cols=3)
    table.style = doc.styles["Table Grid"]
    table._tbl.tblPr.append(parse_xml(f'<w:tblCellMar {nsdecls("w")}><w:left w:w="170" w:type="dxa"/>'
                                      '<w:right w:w="57" w:type="dxa"/></w:tblCellMar>'))
    for n, cell in enumerate(table._cells):
        cell.text = f"{words.split()[n % 6]}{n}"
    # a style both files call "Note" by id, each by its own name and look (ids are
    # Word's language-specific short names, so files of different Words share them)
    label, look_xml = v["note"]
    styles.append(parse_xml(f'<w:style {nsdecls("w")} w:type="paragraph" w:customStyle="1" w:styleId="Note">'
                            f'<w:name w:val="{label}"/><w:basedOn w:val="Normal"/><w:rPr>{look_xml}</w:rPr></w:style>'))
    doc.add_paragraph(f"{label}: {words.split()[2]} {words.split()[3]}", style=label)
    # a table with no style takes the default table style, whose cell margins differ
    plain = styles.find(f'{qn("w:style")}[@{qn("w:styleId")}="TableNormal"]')
    plain.find(f'{qn("w:tblPr")}/{qn("w:tblCellMar")}/{qn("w:left")}').set(qn("w:w"), str(v["plain_cell_margin"]))
    bare = doc.add_table(rows=1, cols=2)
    for own_style in bare._tbl.tblPr.findall(qn("w:tblStyle")):
        bare._tbl.tblPr.remove(own_style)
    bare.cell(0, 0).text, bare.cell(0, 1).text = f"{words.split()[4]}!", f"{words.split()[5]}!"
    if local_ids:
        for ref in styles.iter(qn("w:basedOn"), qn("w:next"), qn("w:link")):
            if ref.get(qn("w:val")) == "Normal":
                ref.set(qn("w:val"), "a")
        doc.styles["Normal"].element.set(qn("w:styleId"), "a")
        styles.append(parse_xml(f'<w:style {nsdecls("w")} w:type="paragraph" w:customStyle="1" w:styleId="QuoteNote">'
                                '<w:name w:val="Quote note"/><w:basedOn w:val="a"/><w:rPr><w:i/></w:rPr></w:style>'))
        doc.add_paragraph(f"{words.split()[1]} quoted", style="Quote note")
    path = directory / name
    doc.save(str(path))
    return path


BOOK_TITLE, BOOK_AUTHOR = "Small Book: A Test", "Ann Author"
BOOK_HEADER = "SMALL BOOK"      # the running header of every text page
# each paragraph as printed: lines, and (text, font) runs within a line
BOOK_PAGES = [
    [("h1", "Chapter 1: Getting Started"), ("h2", "First steps"),
     ("p", ["This paragraph runs over two lines and", "keeps going until the very end."]),
     ("p", ["A word split at the end of a line: con-", "version, which a book must join again."]),
     ("p", [[("Some text is ", "helv"), ("important", "hebo"), (" and some is ", "helv"), ("leaning", "heit"), (".", "helv")]]),
     ("p", ["The last paragraph of this page goes on to a \"quote\""]),
     ("notes", ["First note on the page.", "Second note on the page."])],
    [("p", ["that runs onto the next page and ends here."]), ("img", None),
     ("p", ["A word that keeps its hyphen at a line end is well-", "known to typesetters."]),
     ("p", ["After the picture comes more text."]),
     # a list set in two columns: each item is a paragraph of its own
     ("bullets", [("United Kingdom and Ireland", "www.abc.org.uk"), ("United States", "www.auditedmedia.com")])],
    # a chapter opener over two lines, and a drop cap
    [("h1lines", ["Chapter 2", "Going Further"]), ("h2", "Next steps"),
     ("dropcap", ("T", "he second chapter has a paragraph too."))],
    # front or back matter: the running header carries a roman page number
    [("header", "AFTERWORD | ix"),
     # one printed line read as pieces: words spread by justification, a contents row
     ("row", ["Words", "set", "far", "apart."]), ("row", ["Further reading", "117"]),
     ("p", ["The afterword is short but its paragraph"])],
    # a running title met once, beside the page number as a piece of its own
    [("header", [(60, "x |"), (75, "NOTES ON SOURCES")]), ("p", ["does run over a page break as well."])],
    # two columns side by side: each is read to its end before the other
    [("columns", (["Left column first line", "left column second line."],
                  ["Right column first line", "right column second line."]))],
    # a short section whose running header (no page number) is on two pages only
    [("header", "APPENDIX"), ("p", ["The appendix holds one paragraph."])],
    [("header", "APPENDIX"), ("p", ["And another on its second page."])],
]


def book_pdf(directory: Path, name: str = "book.pdf", soft_hyphens: bool = False) -> Path:
    """A small book as publishers' PDFs are: a picture-only cover, a title
    page, chapters and sections in the bookmarks, a running header and a page
    number on every text page, paragraphs broken into lines (one with a
    hyphenated word, one running onto the next page), bold and italic words
    and a picture, the title and author in the metadata. soft_hyphens: words
    broken by the typesetter end their line in a soft hyphen (as InDesign
    writes them), so a hyphen at a line end is the word's own: well-known."""
    import io

    import fitz
    from PIL import Image, ImageDraw
    path = directory / name
    doc = fitz.open()
    cover = io.BytesIO()
    art = Image.new("RGB", (420, 595), (40, 70, 140))
    ImageDraw.Draw(art).rectangle((60, 200, 360, 320), fill=(240, 200, 60))
    art.save(cover, "PNG")
    doc.new_page(width=420, height=595).insert_image(fitz.Rect(0, 0, 420, 595), stream=cover.getvalue())
    title = doc.new_page(width=420, height=595)
    title.insert_text((60, 200), BOOK_TITLE, fontsize=20, fontname="hebo")
    title.insert_text((60, 240), BOOK_AUTHOR, fontsize=12)
    picture = io.BytesIO()
    Image.new("RGB", (120, 60), (200, 40, 40)).save(picture, "PNG")
    for number, items in enumerate(BOOK_PAGES, start=3):
        page = doc.new_page(width=420, height=595)
        header = dict(items).get("header")
        for x, text in header if isinstance(header, list) else [(60, header or BOOK_HEADER)]:
            page.insert_text((x, 30), text, fontsize=8)
        if not header:
            page.insert_text((205, 575), str(number), fontsize=8)
        y = 80
        for kind, content in items:
            if kind == "header":
                continue
            if kind == "notes":      # footnotes in small type at the foot, each after a raised number
                for n, note in enumerate(content, start=1):
                    page.insert_text((60, 520 + 12 * n - 3), str(n), fontsize=5)
                    page.insert_text((64, 520 + 12 * n), note, fontsize=8)
                continue
            if kind == "row":
                for x, word in zip(range(60, 400, 90), content):
                    page.insert_text((x if word != "117" else 340, y), word, fontsize=11)
                y += 24
                continue
            if kind == "bullets":
                page.insert_font(fontname="dv", fontfile=DEJAVU)      # base 14 fonts have no bullet
                for left, right in content:
                    page.insert_text((60, y), "\u2022", fontsize=11, fontname="dv")
                    page.insert_text((72, y), left, fontsize=11)
                    page.insert_text((230, y), right, fontsize=11)
                    y += 14
                y += 10
                continue
            if kind == "columns":
                for x, column in zip((60, 230), content):
                    page.insert_textbox(fitz.Rect(x, y, x + 150, y + 60), "\n".join(column), fontsize=11)
                continue
            if kind == "h1lines":
                for text in content:
                    page.insert_text((60, y), text, fontsize=16, fontname="hebo")
                    y += 22
                y += 10
                continue
            if kind == "dropcap":
                cap, rest = content
                page.insert_text((60, y + 24), cap, fontsize=40, fontname="helv")
                page.insert_text((60 + fitz.get_text_length(cap, fontsize=40) + 2, y), rest, fontsize=11)
                y += 40
                continue
            if kind in ("h1", "h2"):
                size = 16 if kind == "h1" else 13
                page.insert_text((60, y), content, fontsize=size, fontname="hebo")
                y += size * 2
            elif kind == "img":
                page.insert_image(fitz.Rect(60, y, 180, y + 60), stream=picture.getvalue())
                y += 80
            else:
                plain_font = "helv"
                if soft_hyphens:      # an embedded font keeps U+00AD when read back; base 14 fonts do not
                    page.insert_font(fontname="dv", fontfile=DEJAVU)
                    plain_font = "dv"
                    content = [ln.replace("con-", "con\u00ad") if isinstance(ln, str) else ln for ln in content]
                for line in content:
                    x = 60
                    for text, font in ([(line, plain_font)] if isinstance(line, str) else line):
                        page.insert_text((x, y), text, fontsize=11, fontname=font)
                        x += (fitz.Font(fontfile=DEJAVU).text_length(text, fontsize=11) if font == "dv"
                              else fitz.get_text_length(text, fontname=font, fontsize=11))
                    y += 14
                y += 10
    doc.set_toc([[1, "Cover", 1], [1, "Title page", 2], [1, "Chapter 1: Getting Started", 3],
                 [2, "First steps", 3], [1, "Chapter 2: Going Further", 5], [2, "Next steps", 5],
                 [1, "Afterword", 6], [1, "Appendix", 9]])
    doc.set_metadata({"title": BOOK_TITLE, "author": "Author, Ann(Author)"})      # as publishers write it
    doc.save(str(path))
    doc.close()
    return path


TYPESET_TITLE = "Set in Type"
TYPESET_PAGES = 3


def wide_gamut_icc() -> bytes:
    """An ICC v2 RGB profile with the Adobe RGB (1998) primaries and gamma
    2.2: the same numbers mean more saturated colours than in sRGB."""
    import struct

    def s15(v):
        return struct.pack(">i", round(v * 65536))

    def xyz(x, y, z):
        return b"XYZ \0\0\0\0" + s15(x) + s15(y) + s15(z)

    def text(t):
        return b"desc\0\0\0\0" + struct.pack(">I", len(t) + 1) + t.encode() + b"\0" + b"\0" * 12 + b"\0" * 67

    curve = b"curv\0\0\0\0" + struct.pack(">IH", 1, round(2.2 * 256)) + b"\0\0"
    tags = [(b"desc", text("Wide gamut test")), (b"wtpt", xyz(0.9642, 1.0, 0.8249)),
            (b"rXYZ", xyz(0.6097, 0.3111, 0.0195)), (b"gXYZ", xyz(0.2053, 0.6257, 0.0609)),
            (b"bXYZ", xyz(0.1492, 0.0632, 0.7446)),
            (b"rTRC", curve), (b"gTRC", curve), (b"bTRC", curve), (b"cprt", b"text\0\0\0\0none\0\0\0\0")]
    offset = 128 + 4 + 12 * len(tags)
    table, data = struct.pack(">I", len(tags)), b""
    for sig, body in tags:
        table += sig + struct.pack(">II", offset + len(data), len(body))
        data += body + b"\0" * (-len(body) % 4)
    size = offset + len(data)
    header = (struct.pack(">I", size) + b"none" + bytes([2, 0x10, 0, 0]) + b"mntrRGB XYZ " + b"\0" * 12
              + b"acspAPPL" + b"\0" * 24 + s15(0.9642) + s15(1.0) + s15(0.8249) + b"\0" * 48)
    return header + table + data


TYPESET_LIGATURE_WORD = "profile"
TYPESET_SHARED = "non\u00a0breaking soft\u00adly well-set"      # no-break space and soft hyphen: the glyphs of " " and "-"
TYPESET_HIDDEN = "Hidden words a search finds"


def _typeset_extras(doc, page, roman: bytes) -> None:
    """What printers' PDFs carry and insert_text does not make: a ligature
    (one glyph read as "fi"), a simple font whose encoding draws two
    characters with one glyph, and invisible text (a scan's OCR layer)."""
    import fitz
    font = fitz.Font(fontbuffer=roman)
    gids = [font.has_glyph(ord(c)) for c in "pro"] + [font.has_glyph(0xFB01)] + [font.has_glyph(ord(c)) for c in "le"]
    fonts = {f[4]: f[0] for f in page.get_fonts()}
    lig = "".join(f"{g:04x}" for g in gids)
    ops = f"q BT /rm 11 Tf 1 0 0 1 300 520 Tm <{lig}> Tj ET Q\n"
    kind, value = doc.xref_get_key(fonts["rm"], "ToUnicode")      # the ligature reads as its letters
    cmap = int(value.split()[0])
    doc.update_stream(cmap, doc.xref_stream(cmap).replace(
        b"endcmap", f"1 beginbfchar\n<{gids[3]:04x}> <00660069>\nendbfchar\nendcmap".encode(), 1))
    ttf = fitz.Font(fontfile=DEJAVU)
    widths = " ".join(str(round(ttf.glyph_advance(ord(bytes([c]).decode("cp1252", "replace"))) * 1000))
                      for c in range(32, 256))
    program = doc.get_new_xref()
    doc.update_object(program, "<< >>")
    doc.update_stream(program, Path(DEJAVU).read_bytes())
    descriptor = doc.get_new_xref()
    doc.update_object(descriptor, f"<< /Type /FontDescriptor /FontName /DejaVuSansWin /Flags 32 /FontBBox [-1021 -463 1793 1232] "
                                  f"/ItalicAngle 0 /Ascent 928 /Descent -236 /CapHeight 729 /StemV 80 /FontFile2 {program} 0 R >>")
    spoken = doc.get_new_xref()      # what each code reads as: the codes of "space" and "hyphen" read apart
    doc.update_object(spoken, "<< >>")
    pairs = "".join(f"<{c:02x}> <{ord(bytes([c]).decode('cp1252', 'replace')):04x}>\n" for c in range(32, 256))
    doc.update_stream(spoken, ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Win def "
                               "1 begincodespacerange <00> <ff> endcodespacerange\n"
                               f"224 beginbfchar\n{pairs}endbfchar\nendcmap CMapName currentdict /CMap defineresource pop end end").encode())
    simple = doc.get_new_xref()
    doc.update_object(simple, f"<< /Type /Font /Subtype /TrueType /BaseFont /DejaVuSansWin /FirstChar 32 /LastChar 255 "
                              f"/Widths [{widths}] /Encoding /WinAnsiEncoding /FontDescriptor {descriptor} 0 R "
                              f"/ToUnicode {spoken} 0 R >>")
    holder, key = page.xref, "Resources"
    for part in ("Resources", "Font"):      # each may be an object of its own
        kind, value = doc.xref_get_key(holder, part if holder != page.xref or part == "Resources" else key)
        if kind == "xref":
            holder, key = int(value.split()[0]), None
        else:
            key = part if key is None else f"{key}/{part}" if part != "Resources" else part
    doc.xref_set_key(holder, f"{key}/win" if key else "win", f"{simple} 0 R")
    shared = TYPESET_SHARED.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    octal = "".join(chr(c) if 32 <= c < 127 else f"\\{c:03o}" for c in shared)
    ops += f"q BT /win 11 Tf 1 0 0 1 60 560 Tm ({octal}) Tj ET Q\n"
    ops += f"q BT 3 Tr /rm 11 Tf 1 0 0 1 60 600 Tm <{''.join(f'{font.has_glyph(ord(c)):04x}' for c in TYPESET_HIDDEN)}> Tj ET Q\n"
    xref = page.get_contents()[-1]
    doc.update_stream(xref, doc.xref_stream(xref) + ops.encode())


def typeset_pdf(directory: Path, name: str = "typeset.pdf") -> Path:
    """A book typeset as a printer's PDF is: its fonts embedded (a CFF serif
    in roman, bold and italic, a TrueType sans), coloured text, a rule, a
    picture, a page of another size, bookmarks; one line is left in a font
    the PDF does not carry (Helvetica)."""
    import io

    import fitz
    from PIL import Image
    path = directory / name
    doc = fitz.open()
    fonts = {"rm": fitz.Font("tiro").buffer, "bf": fitz.Font("tibo").buffer, "it": fitz.Font("tiit").buffer}
    picture = io.BytesIO()
    Image.new("RGB", (90, 60), (30, 120, 60)).save(picture, "PNG")
    photo = io.BytesIO()      # a photograph whose colour profile the PDF keeps beside it, as on a book's cover
    Image.new("RGB", (90, 60), (40, 160, 190)).save(photo, "JPEG", quality=95)
    profile = doc.get_new_xref()
    doc.update_object(profile, "<< /N 3 >>")
    doc.update_stream(profile, wide_gamut_icc())
    for n, (width, height) in enumerate([(432, 648), (432, 648), (360, 540)][:TYPESET_PAGES]):
        page = doc.new_page(width=width, height=height)
        for key, buffer in fonts.items():
            page.insert_font(fontname=key, fontbuffer=buffer)
        page.insert_font(fontname="sans", fontfile=DEJAVU)
        page.insert_text((60, 40), f"SET IN TYPE  {n + 1}", fontsize=7, fontname="sans", color=(0.5, 0.1, 0.1))
        page.draw_line((60, 46), (width - 60, 46), color=(0.2, 0.2, 0.2), width=0.6)
        bar = (f"q BT /sans 1 Tf 7 0 0 16 {width - 70} {height - 44} Tm <0060> Tj ET Q\n").encode()      # a tall bar: a glyph set higher than wide
        doc.update_stream(page.get_contents()[-1], doc.xref_stream(page.get_contents()[-1]) + bar)
        y = 90
        page.insert_text((60, y), f"Chapter {n + 1}", fontsize=18, fontname="bf")
        y += 30
        for line in ("Office fittings are typeset by hand with care,",
                     "and every letter sits where the printer set it."):
            page.insert_text((60, y), line, fontsize=11, fontname="rm")
            y += 14
        page.insert_text((60, y), "A line in italic type.", fontsize=11, fontname="it")
        y += 14
        page.insert_text((60, y), "A line in a font the file does not carry.", fontsize=11, fontname="helv")
        page.insert_image(fitz.Rect(60, y + 20, 150, y + 80), stream=picture.getvalue())
        photo_xref = page.insert_image(fitz.Rect(170, y + 20, 260, y + 80), stream=photo.getvalue())
        doc.xref_set_key(photo_xref, "ColorSpace", f"[/ICCBased {profile} 0 R]")
    _typeset_extras(doc, doc[0], fonts["rm"])
    doc.set_toc([[1, "Chapter 1", 1], [2, "Inside", 2], [1, "Chapter 3", 3]][:TYPESET_PAGES])
    doc.set_metadata({"title": TYPESET_TITLE, "author": BOOK_AUTHOR})
    doc.save(str(path))
    doc.close()
    return path


LIBERATION_SERIF = "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
LIBERATION_SERIF_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"
LETTER_SIZE = 14.0
LETTER_LEFT, LETTER_RIGHT, LETTER_INDENT = 85.0, 560.0, 35.0
LETTER_PITCH = 18.0           # not single spacing: exact line spacing must be kept
LETTER_PARAGRAPH_GAP = 6.0    # space after a paragraph
LETTER_JITTER = 0.6           # another producer places lines this far off their edge
LETTER_PARAGRAPHS = [
    "The regional office has considered your requests of the first and second of "
    "November about an electronic service for filing an application and receiving "
    "a certificate in electronic form with the information entered into the state "
    "register under your name, and informs you of the following.",
    "Under article eleven of the law on the register and on the documents which "
    "confirm citizenship, information from the register is obtained in the way "
    "the law sets, and the certificate is issued as an extract from the register.",
    "A certificate is issued on paper or in electronic form within three working "
    "days of the application, which states the surname, the name and the unique "
    "number of the record in the register together with the details of a document.",
    # a line broken by hand (Shift+Enter): Word justifies it, its trailing space too
    "The certificate states the details of the person and of the document\n"
    "and is signed with the qualified electronic signature of the officer who issued it.",
    # broken by hand where no word processor would have pulled the next word up (it
    # would take narrowing the spaces by 27%): only the trailing spaces tell
    "A copy of the decision is sent to the applicant by post or by electronic mail\n"
    "under the rules of the office.",
]
LETTER_PAGE2 = [
    "At present the electronic filing of such an application and the electronic "
    "certificate have not been introduced, so for now a paper certificate is obtained "
    "by applying in person to any territorial office with an identity document.",
]
LETTER_HEADER = ("REGIONAL OFFICE", "To Mr Example")
LETTER_STAMP_PT = (150.0, 700.0, 440.0, 760.0)


def _shaded(page, words, y, left, right, size, last):
    """A white box under each word, as Word prints a paragraph with white
    shading: painted first, the word over it."""
    import fitz
    font = fitz.Font(fontfile=LIBERATION_SERIF)
    widths = [font.text_length(w, size) for w in words]
    gap = font.text_length(" ", size) if last or len(words) < 2 else (right - left - sum(widths)) / (len(words) - 1)
    x = left
    for width in widths:
        page.draw_rect(fitz.Rect(x, y - size * 0.9, x + width + gap, y + size * 0.25), color=None, fill=(1, 1, 1))
        x += width + gap


def _justify(page, words, y, left, right, size, last):
    """Set one line as Word does: words apart by spaces, the room left over
    shared among the spaces (a justified line, also one broken by hand), or
    left alone (the last)."""
    import fitz
    font = fitz.Font(fontfile=LIBERATION_SERIF)
    widths = [font.text_length(w.rstrip("\n"), size) for w in words]
    space = font.text_length(" ", size)
    gap = space if last or len(words) < 2 else (right - left - sum(widths)) / (len(words) - 1)
    x = left
    for word, width in zip(words, widths):
        trailing = " " * 6 if word.endswith("\n") else ""      # Word fills a hand-broken line out with spaces
        page.insert_text((x, y), word.rstrip("\n") + trailing, fontname="lib", fontsize=size)
        x += width + gap


WORD_SPACE_SHRINK = 0.2      # Word (compatibility mode 15) narrows the spaces of a justified line this much to fit a word


def _lines(text: str, size: float) -> list[list[str]]:
    """A paragraph broken as Word breaks a justified one: as many words on a
    line as fit with its spaces narrowed by up to a fifth, the first line
    narrower by the indent; a "\n" breaks the line by hand (its last word
    then ends in "\n")."""
    import fitz
    font = fitz.Font(fontfile=LIBERATION_SERIF)
    space = font.text_length(" ", size)
    lines, line = [], []
    for word in text.replace("\n", "\n ").split(" "):
        if not word:
            continue
        room = LETTER_RIGHT - LETTER_LEFT - (0 if lines else LETTER_INDENT)
        wanted = font.text_length(" ".join([*line, word]), size) - WORD_SPACE_SHRINK * space * len(line)
        if line and wanted > room:
            lines.append(line)
            line = []
        line.append(word)
        if word.endswith("\n"):
            lines.append(line)
            line = []
    return [*lines, line] if line else lines


def _clear_breaks(text: str, size: float) -> None:
    """Each line break needs the spaces narrowed by under 15% or over 35%
    to take the next word: Word stops at 20%, LibreOffice (which also kerns)
    a little later, and the converter keeps a break that 30% would undo; a
    break in between could go either way."""
    import fitz
    font = fitz.Font(fontfile=LIBERATION_SERIF)
    space = font.text_length(" ", size)
    lines = _lines(text, size)
    for n, words in enumerate(lines[:-1]):
        if words[-1].endswith("\n"):
            continue      # broken by hand
        room = LETTER_RIGHT - LETTER_LEFT - (LETTER_INDENT if n == 0 else 0)
        shrink = (font.text_length(" ".join([*words, lines[n + 1][0]]), size) - room) / (space * len(words))
        assert not 0.15 <= shrink <= 0.35, (text[:30], n, shrink)


def _paragraphs(page, paragraphs, y, shaded=False):
    for text in paragraphs:
        _clear_breaks(text, LETTER_SIZE)
        lines = _lines(text, LETTER_SIZE)
        for n, words in enumerate(lines):
            jitter = LETTER_JITTER * (1 if (n + len(text)) % 2 else -1)
            left = LETTER_LEFT + (LETTER_INDENT if n == 0 else 0) + jitter
            if shaded:
                _shaded(page, [w.rstrip("\n") for w in words], y, left, LETTER_RIGHT + jitter, LETTER_SIZE,
                        n == len(lines) - 1)
            _justify(page, words, y, left, LETTER_RIGHT + jitter, LETTER_SIZE, n == len(lines) - 1)
            y += LETTER_PITCH
        y += LETTER_PARAGRAPH_GAP
    return y


def letter_pdf(directory: Path, name: str = "letter.pdf") -> Path:
    """An official letter as a word processor prints it: A4, a serif at 14 pt,
    paragraphs justified (the spaces widened) with a first-line indent; a
    two-column header, the addressee, and a stamp that is a black JPEG
    showing its text through a soft mask; a second page."""
    import io

    import fitz
    from PIL import Image, ImageDraw
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=595.3, height=841.9)
    page.insert_font(fontname="lib", fontfile=LIBERATION_SERIF)
    page.insert_font(fontname="libb", fontfile=LIBERATION_SERIF_BOLD)
    page.insert_text((90, 120), LETTER_HEADER[0], fontname="libb", fontsize=12)
    page.insert_text((340, 120), LETTER_HEADER[1] + "    ", fontname="libb", fontsize=14)      # trailing spaces, as PDFs carry them
    _paragraphs(page, LETTER_PARAGRAPHS, 200.0)
    black = io.BytesIO()
    Image.new("RGB", (580, 120), (0, 0, 0)).save(black, "JPEG")
    mask = Image.new("L", (580, 120), 0)
    ImageDraw.Draw(mask).rectangle((10, 10, 110, 110), fill=255)
    ImageDraw.Draw(mask).text((130, 40), "SIGNED ELECTRONICALLY", fill=255, font=_font())
    shown = io.BytesIO()
    mask.save(shown, "PNG")
    page.insert_image(fitz.Rect(*LETTER_STAMP_PT), stream=black.getvalue(), mask=shown.getvalue())
    page = doc.new_page(width=595.3, height=841.9)
    page.insert_font(fontname="lib", fontfile=LIBERATION_SERIF)
    page.insert_text((294, 40), "2", fontname="lib", fontsize=12)
    _paragraphs(page, LETTER_PAGE2, 80.0, shaded=True)      # its words on white boxes
    doc.save(str(path))
    doc.close()
    return path


CV_MARGINS_CM = {"top": 1.0, "bottom": 1.0, "left": 1.2, "right": 1.2}
CV_NAME = "ALEX EXAMPLE"
CV_CONTACTS = ["Kyiv, Ukraine | +380 00 000 0000 | alex@example.com",
               "Telegram: @example | LinkedIn: linkedin.com/in/example | GitHub: github.com/example"]
CV_PROFILE = ("Marketing student finishing a bachelor's degree, graduate of an online course for business "
              "assistants, with an internship at a bank behind him: data collection and analysis, "
              "comparison tables and reports with recommendations. Automates routine work with AI tools "
              "and is ready to take on administrative, communication and operational support of a manager.")
CV_ROLES = [("First Bank - Marketing intern", "15.06.2026 - 10.07.2026"),
            ("State Technical University", "01.09.2023 - 30.06.2027")]
CV_BULLETS = [
    "Automated data collection with scrapers and audited the bank's social media communication: "
    "two hundred posts over half a year compared with three competitors",
    "Compared three product lines of the bank with fifteen products of ten competing banks "
    "on more than twenty parameters in a shared spreadsheet",
    "Prepared a report on the bank's marketing",
]


def _cv_bullets(doc):
    """A bullet list as a word processor writes it: "•" hanging 0.4 cm left of the text."""
    from docx.oxml import parse_xml
    numbering = doc.part.numbering_part.element
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    numbering.insert(0, parse_xml(
        f'<w:abstractNum {w} w:abstractNumId="90"><w:multiLevelType w:val="hybridMultilevel"/>'
        f'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/>'
        f'<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="284" w:hanging="227"/></w:pPr></w:lvl></w:abstractNum>'))
    numbering.append(parse_xml(f'<w:num {w} w:numId="90"><w:abstractNumId w:val="90"/></w:num>'))
    return 90


def cv_docx(directory: Path, name: str = "cv.docx") -> Path:
    """A one-page CV as people write it in a word processor: narrow margins,
    a centred name and contact lines, headings with space around them, a
    justified profile, "role <right tab> dates" lines, bullets that wrap."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import parse_xml
    from docx.shared import Cm, Pt
    path = directory / name
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    for side, cm in CV_MARGINS_CM.items():
        setattr(section, f"{side}_margin", Cm(cm))
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Liberation Serif", Pt(12)
    normal.paragraph_format.space_after, normal.paragraph_format.space_before = Pt(0), Pt(0)
    text_width = section.page_width - section.left_margin - section.right_margin
    bullets = _cv_bullets(doc)
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'

    def para(text, align=WD_ALIGN_PARAGRAPH.LEFT, size=12, bold=False, before=0, after=0):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(before), Pt(after)
        run = p.add_run(text)
        run.font.size, run.bold = Pt(size), bold
        return p

    def heading(text):
        para(text, bold=True, before=5, after=2)

    para(CV_NAME, WD_ALIGN_PARAGRAPH.CENTER, size=16, bold=True)
    for line in CV_CONTACTS:
        para(line, WD_ALIGN_PARAGRAPH.CENTER)
    heading("PROFILE")
    para(CV_PROFILE, WD_ALIGN_PARAGRAPH.JUSTIFY)
    heading("EXPERIENCE")
    for n, (role, dates) in enumerate(CV_ROLES):
        if n:
            heading("EDUCATION")
        p = para(f"{role}\t{dates}")
        p.paragraph_format.tab_stops.add_tab_stop(text_width, WD_TAB_ALIGNMENT.RIGHT)
        if not n:
            for item in CV_BULLETS:
                b = para(item)
                b._p.get_or_add_pPr().insert(0, parse_xml(
                    f'<w:numPr {w}><w:ilvl w:val="0"/><w:numId w:val="{bullets}"/></w:numPr>'))
    doc.save(str(path))
    return path


def cv_pdf(directory: Path, name: str = "cv.docx") -> Path:
    """cv_docx printed to PDF by LibreOffice, as the CV the user converts was."""
    from app.engines import engine_libreoffice
    return Path(engine_libreoffice(str(cv_docx(directory, name)), str(directory), "pdf"))


LETTERHEAD_MARGINS_CM = {"top": 1.7, "bottom": 2.0, "left": 3.0, "right": 1.0}
LETTERHEAD_EMBLEM_PT = (64.0, 72.0)          # the coat of arms over the header, centred
LETTERHEAD_HEADER = ["MINISTRY OF EXAMPLES", "(Examples)"]
LETTERHEAD_ADDRESS = "1 Example Street, Sample City 00000, phone (000) 000-00-00, fax 000-00-00"
LETTERHEAD_EMAIL = "  e-mail: office@example.org,  code  00000000"   # typed with spaces in front
LETTERHEAD_NUMBER_LINE = "from _______ 20___ No  _____________     To  No _________ from ______ 20___"
LETTERHEAD_ADDRESSEE = ["Alex Example", "alex@example.com"]
LETTERHEAD_SUBJECT = "On the request"
LETTERHEAD_SALUTATION = "Dear Mr Example!"
LETTERHEAD_BODY = [
    ("The ministry has read your request of 01.11.2026 about an internship in the department of examples "
     "and answers as follows."),
    ("Internships are governed by the rules of the civil service and by the order of the ministry on "
     "internships for young people who do not hold a civil service post, registered with the ministry "
     "of justice on the first of October under number 0000/00000."),
    ("A call for interns is published on the official web site of the ministry in the section on "
     "internships. As of today no decision to hold an internship has been taken this year."),
    ("We thank you for filling in the form and for taking the test on motivation. The personnel service "
     "keeps a pool of candidates, among them for internships, and your form has been passed on to the "
     "department of examples, which will consider it when a call is announced."),
]
LETTERHEAD_THANKS = "Thank you for your interest in working at the ministry."
LETTERHEAD_SIGNATURE = ("Director of the Department of Personnel", "and Organisational Development",
                        "Sam SAMPLE")
LETTERHEAD_EXECUTOR = "Pat Person, 000 00 00"
# The e-document stamp a document system prints over the page: a QR code, a
# column of lines beside it, and a second column with a barcode.
LETTERHEAD_QR_PT = (70.0, 776.0, 132.0, 838.0)
LETTERHEAD_STAMP_LEFT = [(143.0, 784.6, "E-DOCUMENT SYSTEM OF THE MINISTRY"),
                         (143.0, 801.7, "Certificate 00000000AAAA1111BBBB2222CCCC3333DDDD"),
                         (143.0, 812.6, "Signer Sample Sam"),
                         (143.0, 823.6, "Valid from 01.01.2025 10:00:00 to 01.01.2027 10:00:00")]
LETTERHEAD_STAMP_RIGHT = [(396.8, 784.6, "Ministry of Examples"),
                          (383.3, 826.9, "00000-00/E-0000/0000 of 01.12.2026")]
LETTERHEAD_BARCODE = (410.1, 807.1, "AB>$5C}>h>tR]Q")
LETTERHEAD_BARCODE_FONT = "TestCODE128"
LETTERHEAD_EMAIL_LINK = "office@example.org"
LETTERHEAD_LEFT_PT, LETTERHEAD_RIGHT_PT = 85.04, 566.93
LETTERHEAD_EMBLEM_SHADING_PT = (78.0, 89.5, 101.0, 112.5, 121.7)     # the form's bands under the coat of arms
LETTERHEAD_CONDENSED_TW = -3    # the header lines are set condensed by 0.15 pt, as on the ministry's form
LIBERATION_SANS = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"


def barcode_font(directory: Path) -> Path:
    """A barcode font as document systems embed one (its name says CODE128):
    every character a few black bars, 2.6 em tall, nothing like a letter."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    path = directory / f"{LETTERHEAD_BARCODE_FONT}.ttf"
    if path.exists():
        return path
    chars = [chr(c) for c in range(33, 127)]
    names = [".notdef", "space"] + [f"g{ord(c)}" for c in chars]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({32: "space", **{ord(c): f"g{ord(c)}" for c in chars}})
    glyphs, metrics = {}, {}
    for name in names:
        pen = TTGlyphPen(None)
        if name.startswith("g"):
            code, x = int(name[1:]), 0
            for bit in range(4):        # bars 80 or 160 units wide, by the character's bits
                width = 160 if code >> bit & 1 else 80
                pen.moveTo((x, -200)); pen.lineTo((x, 2400)); pen.lineTo((x + width, 2400))
                pen.lineTo((x + width, -200)); pen.closePath()
                x += width + 80
        glyphs[name] = pen.glyph()
        metrics[name] = (1100 if name.startswith("g") else 500, 0)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=2400, descent=-200)
    fb.setupNameTable({"familyName": LETTERHEAD_BARCODE_FONT, "styleName": "Regular",
                       "psName": LETTERHEAD_BARCODE_FONT})
    fb.setupOS2(sTypoAscender=2400, sTypoDescender=-200, usWinAscent=2400, usWinDescent=200)
    fb.setupPost()
    fb.save(str(path))
    return path


def _picture(path: Path, size: tuple[int, int], seed: int, emblem: bool) -> Path:
    """A synthetic coat of arms (a shield) or QR code (random modules)."""
    import random

    from PIL import Image, ImageDraw
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    w, h = size
    if emblem:
        shield = [(4, 4), (w - 4, 4), (w - 4, h * 0.6), (w / 2, h - 4), (4, h * 0.6)]
        draw.polygon(shield, outline="black", width=6)
        draw.line([(w / 2, 16), (w / 2, h - 24)], fill="black", width=8)
        draw.line([(w * 0.25, h * 0.3), (w * 0.75, h * 0.3)], fill="black", width=6)
    else:
        rnd, cell = random.Random(seed), w // 29
        for i in range(29):
            for j in range(29):
                if rnd.random() < 0.5:
                    draw.rectangle([i * cell, j * cell, (i + 1) * cell - 1, (j + 1) * cell - 1], fill="black")
    img.save(path)
    return path


def letterhead_docx(directory: Path, name: str = "letterhead.docx") -> Path:
    """An outgoing letter on a ministry's letterhead, as a word processor
    sets it: the coat of arms and centred header lines (condensed), a
    number line with typed runs of spaces, the addressee on the right, a justified body, the
    signature on a right tab and the executor in small print."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import parse_xml
    from docx.shared import Cm, Pt
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    path = directory / name
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    for side, cm in LETTERHEAD_MARGINS_CM.items():
        setattr(section, f"{side}_margin", Cm(cm))
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Liberation Serif", Pt(12)
    normal.paragraph_format.space_after, normal.paragraph_format.space_before = Pt(0), Pt(0)
    text_width = section.page_width - section.left_margin - section.right_margin

    def para(text, align=WD_ALIGN_PARAGRAPH.LEFT, size=12, bold=False, before=0, first=0, left=0, spacing=0):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.first_line_indent, p.paragraph_format.left_indent = Pt(first), Pt(left)
        lines = text.split("\n")
        for n, line in enumerate(lines):
            run = p.add_run(line)
            run.font.size, run.bold = Pt(size), bold
            if spacing:
                run._r.get_or_add_rPr().append(parse_xml(f'<w:spacing {w} w:val="{spacing}"/>'))
            if n < len(lines) - 1:
                run.add_break()
        return p

    centre = WD_ALIGN_PARAGRAPH.CENTER
    emblem = _picture(directory / "emblem.png", (128, 144), 1, emblem=True)
    p = doc.paragraphs[0] if doc.paragraphs else doc.add_paragraph()
    p.alignment = centre
    p.add_run().add_picture(str(emblem), width=Pt(LETTERHEAD_EMBLEM_PT[0]), height=Pt(LETTERHEAD_EMBLEM_PT[1]))
    tight = LETTERHEAD_CONDENSED_TW
    para(LETTERHEAD_HEADER[0], centre, 16, bold=True, spacing=tight)
    para(LETTERHEAD_HEADER[1], centre, 16, spacing=tight)
    para(LETTERHEAD_ADDRESS, centre, spacing=tight)
    para(LETTERHEAD_EMAIL, centre, spacing=tight)
    para(LETTERHEAD_NUMBER_LINE, size=14, before=10, spacing=tight)
    para(LETTERHEAD_ADDRESSEE[0], bold=True, before=10, left=270)
    para(LETTERHEAD_ADDRESSEE[1], left=270)
    para(LETTERHEAD_SUBJECT, before=12)
    para(LETTERHEAD_SALUTATION, centre, bold=True)
    for n, text in enumerate(LETTERHEAD_BODY):
        para(text, WD_ALIGN_PARAGRAPH.JUSTIFY, before=12 if n == 0 else 0, first=28.35)
    para(LETTERHEAD_THANKS, first=28.35)
    para("Yours faithfully", before=22, first=28.35)
    para(LETTERHEAD_SIGNATURE[0], bold=True, before=14)
    p = para(f"{LETTERHEAD_SIGNATURE[1]}\t{LETTERHEAD_SIGNATURE[2]}", bold=True)
    p.paragraph_format.tab_stops.add_tab_stop(text_width, WD_TAB_ALIGNMENT.RIGHT)
    para(LETTERHEAD_EXECUTOR, size=9, before=20)
    doc.save(str(path))
    return path


def letterhead_pdf(directory: Path, name: str = "letterhead.docx") -> Path:
    """letterhead_docx printed to PDF by LibreOffice, then stamped by a
    document system: a QR code, two columns of small print (a sans serif), a barcode.
    The header as Word prints the form: a white shading under the coat of
    arms' lower half and under the e-mail line, the address a link,
    underlined (Word's strokes keep the PDF's default miter limit, 10;
    LibreOffice's do not)."""
    import fitz

    from app.engines import engine_libreoffice
    printed = Path(engine_libreoffice(str(letterhead_docx(directory, name)), str(directory), "pdf"))
    doc = fitz.open(printed)
    page = doc[0]
    page.insert_font(fontname="stamp", fontfile=LIBERATION_SANS)
    page.insert_font(fontname="bars", fontfile=str(barcode_font(directory)))
    for top, bottom in itertools.pairwise(LETTERHEAD_EMBLEM_SHADING_PT):     # one band a line, edge to edge
        page.draw_rect(fitz.Rect(LETTERHEAD_LEFT_PT, top, LETTERHEAD_RIGHT_PT, bottom),
                       color=None, fill=(1, 1, 1), overlay=False)
    link = page.search_for(LETTERHEAD_EMAIL_LINK)[0]
    under = link.y1 - 1.6                       # the underline, 1.4 pt under the baseline
    page.draw_rect(fitz.Rect(LETTERHEAD_LEFT_PT, under + 1.0 - 13.8, LETTERHEAD_RIGHT_PT, under + 1.0),
                   color=None, fill=(1, 1, 1), overlay=False)     # its middle 5.9 pt over the underline
    page.draw_line((link.x0, under), (link.x1, under), color=(0, 0, 1), width=0.5888)     # Word's
    qr = _picture(directory / "qr.png", (290, 290), 7, emblem=False)
    page.insert_image(fitz.Rect(*LETTERHEAD_QR_PT), filename=str(qr))
    for x, y, text in LETTERHEAD_STAMP_LEFT + LETTERHEAD_STAMP_RIGHT:
        page.insert_text((x, y), text, fontname="stamp", fontsize=9)
    x, y, text = LETTERHEAD_BARCODE
    page.insert_text((x, y), text, fontname="bars", fontsize=9)
    out = directory / "letterhead-stamped.pdf"
    doc.save(out)
    return out


# A page of label and value lines, ragged on the right, not one of them
# full (a delivery note, an order, a form a service prints); a logo, a
# stamp and a signature.
RAGGED_LEFT_PT, RAGGED_RIGHT_PT = 36.0, 559.0
RAGGED_HEADER = ["EXAMPLE TRADING LLC", "000 000 00 00", "00000, Sample City, 1 Example Street",
                 "Registered under No 00000000 on 01.01.2000"]
RAGGED_TITLE = "Delivery note No 0000001"
RAGGED_NOTE = ("Note: ", ("Delivered on 01.12.2026 at 10:00 to the warehouse of the customer by the courier "
                          "of the sender EXAMPLE TRADING"))
RAGGED_LINES = [   # (label, value), None for a gap
    ("Order number: ", "XX000000"), ("Batch code: ", "000111"), ("Customer: ", "EXAMPLE SHOP"),
    ("Contact person: ", "Sample Person Example Junior"), ("Item code: ", "0000000000"), RAGGED_NOTE, None,
    ("Item: ", "Example widget, large, grey"), ("Colour: ", "grey"),
    ("Shipped on: ", "01.12.2026 10:00:00"), ("Batch code: ", "000222"),
    ("Remarks: ", "none (the boxes were checked by the customer on delivery)"), None,
    ("Boxes: ", "000000000012"), ("Weight: ", "000000 g")]
RAGGED_SIGNATURE = ("Warehouse manager", "Sample S.S.")
RAGGED_LOGO_PT = (36.0, 36.0, 199.5, 70.5)
RAGGED_STAMP_PT = (241.0, 458.4, 328.7, 546.2)        # its white is see-through: a colour key, no soft mask
RAGGED_SIGN_PT = (278.5, 458.4, 391.0, 559.7)         # over the stamp, with a soft mask
LIBERATION_SANS_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
DEJAVU_SANS = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def _ragged_lines(label: str, value: str, size: float, fonts: tuple[str, str]) -> list[list[tuple[str, bool]]]:
    """label and value wrapped as a word processor wraps them at the
    page's right edge: lines of (text, bold) runs."""
    import fitz
    regular, bold = (fitz.Font(fontfile=f) for f in fonts)
    words = [(w, False) for w in label.split()] + [(w, True) for w in value.split()]
    lines, line, width = [], [], 0.0
    for word, strong in words:
        font = bold if strong else regular
        need = font.text_length(word, size) + (regular.text_length(" ", size) if line else 0.0)
        if line and width + need > RAGGED_RIGHT_PT - RAGGED_LEFT_PT:
            lines.append(line)
            line, width, need = [], 0.0, font.text_length(word, size)
        line.append((word, strong))
        width += need
    return [*lines, line]


def _drawn_png(size: tuple[int, int], draw, mode: str = "RGB") -> bytes:
    from PIL import Image, ImageDraw
    img = Image.new(mode, size, (255, 255, 255, 0) if mode == "RGBA" else "white")
    draw(ImageDraw.Draw(img), *size)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def _soft_signature(size: tuple[int, int]) -> bytes:
    """A signature: a stroke with soft, half see-through edges."""
    from PIL import Image, ImageDraw, ImageFilter
    w, h = size
    img = Image.new("RGBA", size, (20, 30, 120, 0))
    ImageDraw.Draw(img).line([(10, h - 40), (w - 10, 30)], fill=(20, 30, 120, 255), width=6)
    out = io.BytesIO()
    img.filter(ImageFilter.GaussianBlur(2)).save(out, "PNG")
    return out.getvalue()


def _stamp_rings(draw, w: int, h: int) -> None:
    """A round stamp: thin rings and strokes, many edges."""
    for inset, width in ((8, 6), (40, 3), (150, 2)):
        draw.ellipse([inset, inset, w - inset, h - inset], outline=(30, 90, 190), width=width)
    for k in range(24):
        x = 60 + 20 * k
        draw.line([(x, 250), (x + 12, 340)], fill=(40, 100, 200), width=3)


def ragged_pdf(directory: Path, fonts: tuple[str, str] = (LIBERATION_SANS, LIBERATION_SANS_BOLD),
               name: str = "ragged.pdf") -> Path:
    """A page of label and value lines (synthetic): a logo with a soft
    mask, an address in small print beside it, a rule, label/value lines
    (values bold) ragged on the right, two of them ending together by
    chance, a note wrapped at the right edge; a title and a name on one
    row; a stamp whose white is a colour key, a signature over it.
    fonts: (regular, bold) files; DEJAVU_SANS is 14% wider than the Arial
    Word sets it in."""
    import fitz
    path = directory / name
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="reg", fontfile=fonts[0])
    page.insert_font(fontname="bold", fontfile=fonts[1])
    regular, strong_font = (fitz.Font(fontfile=f) for f in fonts)
    logo = _drawn_png((654, 138), lambda d, w, h: d.rectangle([10, 20, w - 10, h - 30], fill=(20, 20, 20, 255)), "RGBA")
    page.insert_image(fitz.Rect(*RAGGED_LOGO_PT), stream=logo)
    for n, text in enumerate(RAGGED_HEADER):
        page.insert_text((306.8, 41.8 + 7.9 * n), text, fontname="reg", fontsize=5.25)
    page.draw_rect(fitz.Rect(RAGGED_LEFT_PT, 88.5, RAGGED_RIGHT_PT, 89.2), color=None, fill=(0.93, 0.93, 0.93))
    page.insert_text((RAGGED_LEFT_PT, 115.6), RAGGED_TITLE, fontname="bold", fontsize=13.5)
    y, size = 150.7, 11.25
    for item in RAGGED_LINES:
        if item is None:
            y += 18.0
            continue
        for line in _ragged_lines(*item, size, fonts):
            x = RAGGED_LEFT_PT
            for k, (word, strong) in enumerate(line):
                text = word + (" " if k < len(line) - 1 else "")
                font = strong_font if strong else regular
                page.insert_text((x, y), text, fontname="bold" if strong else "reg", fontsize=size)
                x += font.text_length(text, size)
            y += 16.875
    director, name = RAGGED_SIGNATURE
    page.insert_text((RAGGED_LEFT_PT, 468.8), director, fontname="reg", fontsize=9.75)
    page.insert_text((RAGGED_RIGHT_PT - regular.text_length(name, 9.75), 468.8), name, fontname="reg", fontsize=9.75)
    stamp = page.insert_image(fitz.Rect(*RAGGED_STAMP_PT), stream=_drawn_png((594, 594), _stamp_rings))
    doc.xref_set_key(stamp, "Mask", "[255 255 255 255 255 255]")
    page.insert_image(fitz.Rect(*RAGGED_SIGN_PT), stream=_soft_signature((225, 202)))
    doc.save(path)
    return path


# A book whose links matter: a contents page linking to a chapter and to a
# part of another, a link out to a site and a mail address, a note
# reference to a notes file and back, and a link to nowhere.
LINKED_SITE = ("https://example.org/style-guide", "the style guide")    # "style" set in italics: two runs
LINKED_MAIL = ("mailto:editor@example.org", "write to the editor")
LINKED_NOWHERE = "a page that was cut"
LINKED_FILLER = ("The paragraph is here to fill the page, so that what a link points to lies "
                 "some pages away from the link, as in a real book. ") * 6


def linked_epub(directory: Path, name: str = "linked.epub") -> Path:
    """An EPUB 2 of four files: contents.xhtml (links to ch1.xhtml,
    ch2.xhtml#part2 and ch2.xhtml#old, an <a name>), ch1.xhtml (a site, a
    mail address, a note reference [1] to notes.xhtml#n1, a link to a file
    that is not there), ch2.xhtml (a link within it to #part2, set pages
    in; its id "twice" given twice, linked to from the notes) and
    notes.xhtml (the note, a long paragraph, linked back to ch1.xhtml#r1)."""
    path = directory / name
    page = ('<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml">'
            "<head><title>t</title></head><body>{}</body></html>")
    filler = "".join(f"<p>{LINKED_FILLER}</p>" for _ in range(4))
    files = {
        "contents.xhtml": "<h1>Contents</h1>"
                          '<p><a href="ch1.xhtml">Chapter One: the start</a></p>'
                          '<p><a href="ch2.xhtml#part2">Part two of chapter two</a></p>'
                          '<p><a href="ch2.xhtml#old">An anchor of the old kind</a></p>',
        "ch1.xhtml": "<h1>Chapter One: the start</h1>"
                     f'<p>Read <a href="{LINKED_SITE[0]}">the <i>style</i> guide</a> first, or '
                     f'<a href="{LINKED_MAIL[0]}">{LINKED_MAIL[1]}</a>, as the note says'
                     '<a id="r1" href="notes.xhtml#n1">[1]</a>.</p>'
                     f'<p>A link to <a href="missing.xhtml#x">{LINKED_NOWHERE}</a> stays text.</p>{filler}',
        "ch2.xhtml": '<h1>Chapter Two</h1><p>Skip to <a href="#part2">the second part</a>.</p>'
                     '<p id="twice">The first line named twice.</p>'
                     f'{filler}<p><a name="old"></a>An old kind of anchor names this line.</p>'
                     '<h2 id="part2">Part two begins here</h2><p>The part the contents point to.</p>'
                     '<p id="twice">The second line named twice.</p>',
        "notes.xhtml": "<h1>Notes</h1>"
                       f'<p id="n1"><a href="ch1.xhtml#r1">1.</a> The note the reference points to. {LINKED_FILLER}</p>'
                       '<p><a href="ch2.xhtml#twice">The line named twice</a></p>',
    }
    manifest = "".join(f'<item id="f{k}" href="{n}" media-type="application/xhtml+xml"/>'
                       for k, n in enumerate(files))
    spine = "".join(f'<itemref idref="f{k}"/>' for k in range(len(files)))
    opf = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Linked Book</dc:title>'
           '<dc:language>en</dc:language><dc:identifier id="id">urn:uuid:linked</dc:identifier></metadata>'
           f'<manifest>{manifest}<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/></manifest>'
           f'<spine toc="ncx">{spine}</spine></package>')
    ncx = ('<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
           '<head><meta name="dtb:uid" content="urn:uuid:linked"/></head><docTitle><text>Linked Book</text></docTitle>'
           '<navMap><navPoint id="p1" playOrder="1"><navLabel><text>Contents</text></navLabel>'
           '<content src="contents.xhtml"/></navPoint></navMap></ncx>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                   "</rootfiles></container>")
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/toc.ncx", ncx)
        for n, body in files.items():
            z.writestr(f"OEBPS/{n}", page.format(body))
    return path


# A book a translating tool rewrote: each page's SVG emptied, its text
# put loose in the outer <svg>, after the inner one.
LOOSE_SVG_PAGES = ["The first page's translated text sits loose in its SVG.",
                   "The second page's text, as loose, after an emptied drawing."]
LOOSE_SVG_TITLE = "A drawing's title, not text of the page"


def loose_svg_epub(directory: Path, name: str = "loose-svg.epub") -> Path:
    """An EPUB 2 of a title page (no SVG: the book is not fixed-layout) and
    two pages: <svg><svg>(clip path, empty group, a <title>, an <image>)
    </svg>text</svg>, and <svg>text<svg>(the same, no image)</svg></svg>."""
    import base64
    path = directory / name
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    head = ('<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml">'
            '<head><title>p</title><meta name="viewport" content="width=595, height=842"/></head><body>')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           'width="595" height="842" viewBox="0 0 595 842">')
    pages = {
        "title.xhtml": head + "<h1>Loose Book</h1></body></html>",
    }
    for n, text in enumerate(LOOSE_SVG_PAGES, 1):
        image = '<image xlink:href="dot.png" width="100" height="100"/>' if n == 1 else ""
        drawing = (svg + f"<title>{LOOSE_SVG_TITLE}</title>"
                   '<defs><clipPath id="c"><path d="M0 0H595V842H0Z"/></clipPath></defs>'
                   f'<g clip-path="url(#c)"> </g>{image}</svg>')
        inside = drawing + text if n == 1 else text + drawing       # the text after the drawing, or before it
        pages[f"page{n}.xhtml"] = head + svg + inside + "</svg></body></html>"
    manifest = "".join(f'<item id="f{k}" href="{n}" media-type="application/xhtml+xml"/>' for k, n in enumerate(pages))
    spine = "".join(f'<itemref idref="f{k}"/>' for k in range(len(pages)))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/>'
                   "</rootfiles></container>")
        z.writestr("content.opf",
                   '<?xml version="1.0" encoding="utf-8"?>\n'
                   '<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">'
                   '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Loose Book</dc:title>'
                   '<dc:language>en</dc:language><dc:identifier id="id">urn:uuid:loose</dc:identifier></metadata>'
                   f'<manifest>{manifest}<item id="img" href="dot.png" media-type="image/png"/></manifest>'
                   f"<spine>{spine}</spine></package>")
        z.writestr("dot.png", png)
        for n, body in pages.items():
            z.writestr(n, body)
    return path
