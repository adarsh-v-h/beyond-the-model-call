import cv2
import numpy as np

from app.documents.straighten import straighten

WHITE = (255, 255, 255)


def page(height=1400, width=1000):
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    for i in range(24):
        y = 120 + i * 50
        cv2.putText(
            image, f"Rule {i} of the hall", (90, y), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3
        )
    return image


def turned(image, degrees):
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), degrees, 1)
    return cv2.warpAffine(image, matrix, (width, height), borderValue=WHITE)


def line_sharpness(image):
    ink = (image.mean(axis=2) < 128).sum(axis=1).astype(float)
    return float((np.diff(ink) ** 2).sum())


def test_a_tilted_scan_is_turned_level():
    for degrees, gain in ((-7, 4), (-3, 4), (-0.5, 1.2), (0.5, 1.2), (3, 4), (7, 4)):
        tilted = turned(page(), degrees)
        level = straighten(tilted)
        assert level.shape == tilted.shape
        assert line_sharpness(level) > gain * line_sharpness(tilted)


def test_turning_keeps_the_colours_and_a_white_edge():
    image = page()
    cv2.rectangle(image, (450, 1320), (550, 1380), (220, 30, 30), -1)
    level = straighten(turned(image, 3))
    red, green, blue = level[1350, 500]
    assert red > 180
    assert green < 70
    assert blue < 70
    assert level[:30].min() > 200
    assert level[:, :30].min() > 200


def test_a_level_scan_is_left_as_it_is():
    image = page()
    assert np.array_equal(straighten(image), image)


def test_a_level_page_with_a_large_table_frame_is_left_as_it_is():
    image = page()
    cv2.rectangle(image, (40, 40), (960, 1360), (0, 0, 0), 4)
    assert np.array_equal(straighten(image), image)


def test_a_blank_page_is_left_as_it_is():
    blank = np.full((900, 700, 3), 255, dtype=np.uint8)
    assert np.array_equal(straighten(blank), blank)


def test_a_photo_is_cut_to_the_paper_and_keeps_its_colours():
    paper = page()
    cv2.rectangle(paper, (700, 1150), (900, 1300), (220, 30, 30), -1)
    corners = np.float32([[180, 150], [1130, 230], [1060, 1640], [120, 1560]])
    source = np.float32([[0, 0], [1000, 0], [1000, 1400], [0, 1400]])
    desk = np.full((1800, 1300, 3), 60, dtype=np.uint8)
    matrix = cv2.getPerspectiveTransform(source, corners)
    cv2.warpPerspective(paper, matrix, (1300, 1800), dst=desk, borderMode=cv2.BORDER_TRANSPARENT)
    flat = straighten(desk)
    height, width = flat.shape[:2]
    assert abs(width - 955) < 25
    assert abs(height - 1412) < 25
    assert flat[20:-20, 20:-20].mean() > 200
    red, green, blue = flat[int(height * 0.875), int(width * 0.8)]
    assert red > 180
    assert green < 70
    assert blue < 70
