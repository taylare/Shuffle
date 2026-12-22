"""The things that can be done to a PDF."""
import base64
import io

import pymupdf
from PIL import Image, ImageOps

from documents import DocumentError

# Pictures are limited so that a tiny file cannot expand into a huge one in memory
Image.MAX_IMAGE_PIXELS = 40_000_000
# Compression levels: the resolution pictures are reduced to, and their JPEG quality
COMPRESSION = {"light": (200, 80), "medium": (144, 65), "strong": (96, 45)}


def read_upload(data):
    """Open an uploaded PDF, or turn an uploaded photo into a one page PDF."""
    if data[:1024].lstrip().startswith(b"%PDF"):
        try:
            pdf = pymupdf.open(stream=data, filetype="pdf")
        except Exception:
            raise DocumentError("That PDF is damaged and cannot be opened.", 415)
        if pdf.needs_pass:
            raise DocumentError("That PDF is password protected. Remove the password first.", 415)
        if pdf.page_count == 0:
            raise DocumentError("That PDF has no pages.", 415)
        return pdf

    try:
        picture = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception:
        raise DocumentError("Add a PDF, JPG or PNG file.", 415)
    picture.thumbnail((2400, 2400))
    jpeg = io.BytesIO()
    picture.save(jpeg, "JPEG", quality=85)

    # Fit the picture onto an A4 page, turned to suit its shape
    width, height = (842, 595) if picture.width > picture.height else (595, 842)
    pdf = pymupdf.open()
    pdf.new_page(width=width, height=height).insert_image(pymupdf.Rect(24, 24, width - 24, height - 24), stream=jpeg.getvalue())
    return pdf


def render_page(pdf, number, width):
    """Draw one page as a PNG picture of the given width."""
    page = pdf[number]
    zoom = width / page.rect.width
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")


def add_picture(pdf, number, png_base64, x, y, width):
    """Place a signature or other picture. Positions are fractions of the page as it is seen."""
    page = pdf[number]
    try:
        data = base64.b64decode(png_base64.split(",")[-1], validate=True)
        picture = Image.open(io.BytesIO(data))
        picture.verify()
    except Exception:
        raise DocumentError("That picture could not be read.")
    shown_width = width * page.rect.width
    shown_height = shown_width * picture.height / picture.width
    left = x * page.rect.width - shown_width / 2
    top = y * page.rect.height - shown_height / 2
    seen = pymupdf.Rect(left, top, left + shown_width, top + shown_height)
    page.insert_image(seen * page.derotation_matrix, stream=data, rotate=page.rotation)


def build_export(pdf, pages, watermark="", page_numbers=False, compression=None):
    """Make the finished file: chosen pages, in the chosen order, with any extras."""
    result = pymupdf.open()
    for choice in pages:
        if not 0 <= choice["page"] < pdf.page_count:
            raise DocumentError("One of those pages does not exist.")
        result.insert_pdf(pdf, from_page=choice["page"], to_page=choice["page"])
        added = result[-1]
        added.set_rotation((added.rotation + choice.get("rotate", 0)) % 360)
    if result.page_count == 0:
        raise DocumentError("Keep at least one page.")

    for number, page in enumerate(result, start=1):
        area = page.rect
        if watermark:
            size = min(72, area.width * 1.4 / max(len(watermark), 6))
            middle = pymupdf.Point(area.width / 2, area.height / 2)
            start = pymupdf.Point(middle.x - pymupdf.get_text_length(watermark, "hebo", size) / 2, middle.y)
            unturned = page.derotation_matrix
            page.insert_text(
                start * unturned, watermark, fontname="hebo", fontsize=size, color=(0.5, 0.5, 0.55),
                fill_opacity=0.28, rotate=page.rotation, morph=(middle * unturned, pymupdf.Matrix(35)),
            )
        if page_numbers:
            label = f"{number} of {result.page_count}"
            start = pymupdf.Point((area.width - pymupdf.get_text_length(label, "helv", 10)) / 2, area.height - 22)
            page.insert_text(start * page.derotation_matrix, label, fontname="helv", fontsize=10, rotate=page.rotation)

    if compression:
        resolution, quality = COMPRESSION[compression]
        # Pictures are what make most PDFs large, so those are shrunk
        result.rewrite_images(dpi_threshold=resolution + 1, dpi_target=resolution, quality=quality)
        result.subset_fonts()
    return result.tobytes(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1)
