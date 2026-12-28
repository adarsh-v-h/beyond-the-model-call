import cv2
import numpy as np
import pypdfium2 as pdfium
from pypdfium2 import raw

from app.adapters.ports import Page, TextBox, UnsupportedFile

RENDER_DPI = 200
PDF_POINTS_PER_INCH = 72
IMAGE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")
LINE_END_HYPHEN = "\x02"


def _word(
    text: pdfium.PdfTextPage, place: pdfium.PdfPosConv, characters: list[tuple[str, int]]
) -> TextBox:
    corners = []
    for _, index in characters:
        left, bottom, right, top = text.get_charbox(index)
        corners += [place.to_bitmap(left, bottom), place.to_bitmap(right, top)]
    xs, ys = zip(*corners, strict=True)
    spelling = "".join(character for character, _ in characters)
    return TextBox(spelling, min(xs), min(ys), max(xs), max(ys))


def _is_visible(word: TextBox, bitmap: pdfium.PdfBitmap) -> bool:
    x = (word.x0 + word.x1) / 2
    y = (word.y0 + word.y1) / 2
    return 0 <= x <= bitmap.width and 0 <= y <= bitmap.height


def _words(
    text: pdfium.PdfTextPage, page: pdfium.PdfPage, bitmap: pdfium.PdfBitmap
) -> list[TextBox]:
    place = bitmap.get_posconv(page)
    runs: list[list[tuple[str, int]]] = [[]]
    for index in range(text.count_chars()):
        character = chr(raw.FPDFText_GetUnicode(text, index))
        if character == LINE_END_HYPHEN:
            runs[-1].append(("-", index))
            runs.append([])
        elif character.isspace():
            runs.append([])
        elif character.isprintable():
            runs[-1].append((character, index))
    words = [_word(text, place, run) for run in runs if run]
    return [word for word in words if _is_visible(word, bitmap)]


def _pdf_page(number: int, page: pdfium.PdfPage) -> Page:
    text = page.get_textpage()
    bitmap = page.render(scale=RENDER_DPI / PDF_POINTS_PER_INCH)
    return Page(
        number,
        text.get_text_range(),
        cv2.cvtColor(bitmap.to_numpy(), cv2.COLOR_BGR2RGB),
        _words(text, page, bitmap),
    )


class PdfiumReader:
    def pages(self, data: bytes) -> list[Page]:
        if data.startswith(b"%PDF"):
            return self._pdf_pages(data)
        image = None
        if data.startswith(IMAGE_MAGIC):
            image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise UnsupportedFile("unsupported file")
        return [Page(1, "", cv2.cvtColor(image, cv2.COLOR_BGR2RGB))]

    def _pdf_pages(self, data: bytes) -> list[Page]:
        try:
            document = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as error:
            raise UnsupportedFile("unsupported file") from error
        return [_pdf_page(number, page) for number, page in enumerate(document, start=1)]
