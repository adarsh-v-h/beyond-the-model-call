import cv2
import numpy as np
from rapidocr import RapidOCR

from app.adapters.ports import TextBox


class RapidOcrReader:
    def __init__(self) -> None:
        self._engine: RapidOCR | None = None

    def read(self, image: np.ndarray) -> list[TextBox]:
        if self._engine is None:
            self._engine = RapidOCR()
        result = self._engine(cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
        if result.boxes is None:
            return []
        return [
            TextBox(
                text,
                float(box[:, 0].min()),
                float(box[:, 1].min()),
                float(box[:, 0].max()),
                float(box[:, 1].max()),
            )
            for box, text in zip(result.boxes, result.txts, strict=True)
        ]
