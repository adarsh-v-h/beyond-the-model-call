import cv2
import numpy as np
import pypdfium2 as pdfium

from app.adapters.ports import Page, UnsupportedFile

RENDER_DPI = 200
PDF_POINTS_PER_INCH = 72
IMAGE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")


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
        return [
            Page(
                number,
                page.get_textpage().get_text_range(),
                cv2.cvtColor(
                    page.render(scale=RENDER_DPI / PDF_POINTS_PER_INCH).to_numpy(),
                    cv2.COLOR_BGR2RGB,
                ),
            )
            for number, page in enumerate(document, start=1)
        ]
