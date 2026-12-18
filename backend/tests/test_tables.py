import cv2
import numpy as np

from app.adapters.ports import TextBox
from app.documents.tables import Grid, find_grid, place


def table_image(xs, ys, gaps=()):
    image = np.full((400, 600, 3), 255, dtype=np.uint8)
    for y in ys:
        cv2.line(image, (xs[0], y), (xs[-1], y), (0, 0, 0), 2)
    for x in xs:
        cv2.line(image, (x, ys[0]), (x, ys[-1]), (0, 0, 0), 2)
    for row, col in gaps:
        cv2.line(
            image, (xs[col + 1], ys[row] + 2), (xs[col + 1], ys[row + 1] - 2), (255, 255, 255), 4
        )
    return image


def close(found, wanted):
    return len(found) == len(wanted) and all(
        abs(a - b) <= 3 for a, b in zip(found, wanted, strict=True)
    )


def test_find_grid_finds_lines_and_a_merged_header():
    xs, ys = [50, 200, 350, 500], [50, 120, 190, 260, 330]
    grid = find_grid(table_image(xs, ys, gaps=[(0, 1)]))
    assert grid is not None
    assert close(grid.xs, xs)
    assert close(grid.ys, ys)
    assert grid.joined == frozenset({(0, 1)})


def test_find_grid_without_merged_cells_joins_nothing():
    grid = find_grid(table_image([50, 200, 350, 500], [50, 120, 190, 260]))
    assert grid is not None
    assert grid.joined == frozenset()


def test_find_grid_gives_none_without_a_table():
    image = np.full((400, 600, 3), 255, dtype=np.uint8)
    cv2.putText(image, "Revaluation results", (40, 100), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
    cv2.line(image, (40, 120), (560, 120), (0, 0, 0), 2)
    assert find_grid(image) is None


def test_find_grid_needs_three_rows_and_two_columns():
    assert find_grid(table_image([50, 200, 350, 500], [50, 120, 190])) is None
    assert find_grid(table_image([50, 500], [50, 120, 190, 260])) is None
    assert find_grid(table_image([50, 200, 500], [50, 120, 190, 260])) is not None


def test_place_puts_each_box_in_its_cell_and_fills_merged_runs():
    grid = Grid(xs=[0, 100, 200, 300], ys=[0, 50, 100], joined=frozenset({(0, 1)}))
    boxes = [
        TextBox("B.E. (2022 Scheme)", 120, 10, 180, 40),
        TextBox("V", 220, 60, 240, 90),
        TextBox("Monday", 10, 76, 60, 94),
        TextBox("05-01-2027,", 10, 54, 90, 72),
        TextBox("outside", 400, 10, 410, 20),
    ]
    assert place(boxes, grid) == [
        ["", "B.E. (2022 Scheme)", "B.E. (2022 Scheme)"],
        ["05-01-2027, Monday", "", "V"],
    ]


def test_place_orders_boxes_on_one_line_left_to_right():
    grid = Grid(xs=[0, 300], ys=[0, 50], joined=frozenset())
    boxes = [TextBox("BBOC407", 150, 10, 250, 30), TextBox("BBOK407/", 10, 10, 120, 30)]
    assert place(boxes, grid) == [["BBOK407/ BBOC407"]]
