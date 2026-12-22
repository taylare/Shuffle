"""Editing the words already on a page: find each line, remove it, and write the new one in its place."""
import pymupdf

from documents import DocumentError

# Flags the PDF library uses to describe a font
ITALIC, SERIF, MONO, BOLD = 2, 4, 8, 16
# Built-in fonts, used when the document's own font cannot be reused
STAND_INS = {
    "sans": ("helv", "hebo", "heit", "hebi"),
    "serif": ("tiro", "tibo", "tiit", "tibi"),
    "mono": ("cour", "cobo", "coit", "cobi"),
}
# The direction text runs, mapped to the angle needed to write it the same way
ANGLES = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}


def raw_lines(page):
    """Every horizontal or upright line of text on the page, in reading order."""
    found = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [span for span in line["spans"] if span["text"].strip()]
            direction = tuple(round(value) for value in line["dir"])
            if spans and direction in ANGLES:
                text = "".join(span["text"] for span in line["spans"]).strip()
                # The longest span decides the style of the whole line
                style = max(spans, key=lambda span: len(span["text"]))
                box = pymupdf.Rect(spans[0]["bbox"])
                for span in spans[1:]:
                    box |= pymupdf.Rect(span["bbox"])
                found.append({"text": text, "style": style, "box": box, "origin": spans[0]["origin"], "angle": ANGLES[direction]})
    return found


def list_lines(page):
    """The lines as the browser needs them: boxes are fractions of the page as it is seen."""
    result = []
    for number, line in enumerate(raw_lines(page)):
        seen = line["box"] * page.rotation_matrix
        result.append({
            "line": number,
            "text": line["text"],
            "left": seen.x0 / page.rect.width,
            "top": seen.y0 / page.rect.height,
            "width": seen.width / page.rect.width,
            "height": seen.height / page.rect.height,
        })
    return result


def original_font(pdf, page, style, text):
    """The document's own font, if it is stored in the file and has every letter needed."""
    for entry in page.get_fonts(full=True):
        xref, name = entry[0], entry[3]
        if name.split("+")[-1] != style["font"].split("+")[-1]:
            continue
        buffer = pdf.extract_font(xref)[3]
        if not buffer:
            continue
        try:
            font = pymupdf.Font(fontbuffer=buffer)
        except Exception:
            continue
        if all(letter.isspace() or font.has_glyph(ord(letter)) for letter in text):
            return font, buffer
    return None, None


def stand_in(style):
    flags = style["flags"]
    family = "mono" if flags & MONO else "serif" if flags & SERIF else "sans"
    return STAND_INS[family][bool(flags & BOLD) + 2 * bool(flags & ITALIC)]


def replace_line(pdf, page, number, new_text):
    """Swap one line for new wording. An empty string simply removes the line."""
    lines = raw_lines(page)
    if not 0 <= number < len(lines):
        raise DocumentError("That line has changed. Try again.", 409)
    line = lines[number]
    style, box, angle = line["style"], line["box"], line["angle"]
    text = " ".join(new_text.split())

    # Look up the font before anything is removed, while the page still refers to it
    font, buffer = original_font(pdf, page, style, text) if text else (None, None)

    # Trim the box a little so the lines above and below are left alone
    trim_x, trim_y = (0, box.height * 0.2) if angle in (0, 180) else (box.width * 0.2, 0)
    page.add_redact_annot(pymupdf.Rect(box.x0 + trim_x, box.y0 + trim_y, box.x1 - trim_x, box.y1 - trim_y), fill=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
    if not text:
        return

    name = "shuffle-own" if font else stand_in(style)
    if not font:
        font = pymupdf.Font(name)

    # Shrink longer wording so it stops before the next thing on the same row, or the page edge
    x, y = line["origin"]
    size = style["size"]
    if angle == 0:
        neighbours = [other["box"].x0 for other in lines
                      if other is not line and other["box"].x0 > box.x1 - 1 and abs(other["box"].y0 - box.y0) < box.height / 2]
        limit = min(neighbours, default=(page.rect * page.derotation_matrix).x1 - 18)
        room = max(limit - x - 2, box.width)
    else:
        room = max(box.width, box.height)
    length = font.text_length(text, fontsize=size)
    if length > room:
        size *= room / length

    if buffer:
        page.insert_font(fontname=name, fontbuffer=buffer)
    colour = pymupdf.sRGB_to_pdf(style["color"])
    page.insert_text((x, y), text, fontname=name, fontsize=size, color=colour, rotate=angle)
