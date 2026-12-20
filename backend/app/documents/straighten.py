import cv2
import numpy as np

PAPER_SEARCH_SIZE = 800
PAPER_BLUR = (7, 7)
EDGE_BLUR_SIGMA = 3
EDGE_LOW = 20
EDGE_HIGH = 60
EDGE_KERNEL = np.ones((3, 3), np.uint8)
OUTLINE_TOLERANCES = (0.01, 0.02, 0.03, 0.05)
PAPER_CORNERS = 4
PAPER_MIN_AREA = 0.3
PAPER_MAX_AREA = 0.96
PAPER_MIN_CONTRAST = 40
WHITE = 255

TILT_SEARCH_SIZE = 1000
INK_KERNEL = np.ones((15, 15), np.uint8)
INK_MIN_DARKNESS = 40
MAX_TILT = 8.0
COARSE_STEP = 0.5
FINE_STEP = 0.1
MIN_TILT = 0.3


def _scale(image: np.ndarray, longest_side: int) -> float:
    return longest_side / max(image.shape[:2])


def _resize(image: np.ndarray, scale: float) -> np.ndarray:
    return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def _outlines(gray: np.ndarray) -> list[np.ndarray]:
    bright = cv2.threshold(gray, 0, WHITE, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    soft = cv2.GaussianBlur(gray, (0, 0), sigmaX=EDGE_BLUR_SIGMA)
    edges = cv2.dilate(cv2.Canny(soft, EDGE_LOW, EDGE_HIGH), EDGE_KERNEL)
    return [
        cv2.convexHull(contour)
        for mask in (bright, edges)
        for contour in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    ]


def _four_corners(outline: np.ndarray) -> np.ndarray | None:
    length = cv2.arcLength(outline, True)
    for tolerance in OUTLINE_TOLERANCES:
        polygon = cv2.approxPolyDP(outline, tolerance * length, True)
        if len(polygon) == PAPER_CORNERS:
            return polygon.reshape(PAPER_CORNERS, 2)
    return None


def _is_brighter_than_background(gray: np.ndarray, corners: np.ndarray) -> bool:
    paper = np.zeros(gray.shape, np.uint8)
    cv2.fillConvexPoly(paper, corners.astype(np.int32), WHITE)
    contrast = cv2.mean(gray, paper)[0] - cv2.mean(gray, WHITE - paper)[0]
    return contrast >= PAPER_MIN_CONTRAST


def _find_paper(image: np.ndarray) -> np.ndarray | None:
    scale = _scale(image, PAPER_SEARCH_SIZE)
    small = _resize(image, scale)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_RGB2GRAY), PAPER_BLUR, 0)
    largest_area = PAPER_MIN_AREA
    paper = None
    for outline in _outlines(gray):
        area = cv2.contourArea(outline) / gray.size
        if not largest_area < area < PAPER_MAX_AREA:
            continue
        corners = _four_corners(outline)
        if corners is not None:
            largest_area, paper = area, corners
    if paper is None or not _is_brighter_than_background(gray, paper):
        return None
    return (paper / scale).astype(np.float32)


def _flatten(image: np.ndarray, corners: np.ndarray) -> np.ndarray:
    sums = corners.sum(axis=1)
    differences = np.diff(corners, axis=1)[:, 0]
    top_left, bottom_right = corners[sums.argmin()], corners[sums.argmax()]
    top_right, bottom_left = corners[differences.argmin()], corners[differences.argmax()]
    width = int(
        max(np.linalg.norm(top_right - top_left), np.linalg.norm(bottom_right - bottom_left))
    )
    height = int(
        max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right))
    )
    source = np.array([top_left, top_right, bottom_right, bottom_left], np.float32)
    target = np.array([[0, 0], [width, 0], [width, height], [0, height]], np.float32)
    transform = cv2.getPerspectiveTransform(source, target)
    return cv2.warpPerspective(image, transform, (width, height), flags=cv2.INTER_CUBIC)


def _rotation(image: np.ndarray, degrees: float) -> tuple[np.ndarray, tuple[int, int]]:
    height, width = image.shape[:2]
    return cv2.getRotationMatrix2D((width / 2, height / 2), degrees, 1), (width, height)


def _ink(image: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    small = _resize(gray, _scale(gray, TILT_SEARCH_SIZE))
    darkness = cv2.morphologyEx(small, cv2.MORPH_BLACKHAT, INK_KERNEL)
    return cv2.threshold(darkness, INK_MIN_DARKNESS, 1, cv2.THRESH_BINARY)[1].astype(np.float32)


def _row_sharpness(ink: np.ndarray, degrees: float) -> float:
    ink_per_row = cv2.warpAffine(ink, *_rotation(ink, degrees)).sum(axis=1)
    return float((np.diff(ink_per_row) ** 2).sum())


def _sharpest_turn(ink: np.ndarray, centre: float, reach: float, step: float) -> float:
    turns = np.arange(centre - reach, centre + reach + step / 2, step)
    return float(max(turns, key=lambda degrees: _row_sharpness(ink, degrees)))


def _level_turn(image: np.ndarray) -> float:
    ink = _ink(image)
    if not ink.any():
        return 0.0
    coarse = _sharpest_turn(ink, 0.0, MAX_TILT, COARSE_STEP)
    return _sharpest_turn(ink, coarse, COARSE_STEP, FINE_STEP)


def straighten(image: np.ndarray) -> np.ndarray:
    corners = _find_paper(image)
    if corners is not None:
        return _flatten(image, corners)
    degrees = _level_turn(image)
    if abs(degrees) < MIN_TILT:
        return image
    transform, size = _rotation(image, degrees)
    return cv2.warpAffine(
        image, transform, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
