import pytest

from app.adapters.paddle_text import Region, keep_regions, to_block
from app.adapters.ports import Block
from tests.grids import table as grid


@pytest.mark.parametrize("label", ["doc_title", "paragraph_title"])
def test_a_title_is_a_heading(label):
    assert to_block(label, "Fees") == Block("heading", "Fees")


@pytest.mark.parametrize("label", ["text", "header", "vision_footnote", "some_new_label"])
def test_any_other_text_stays_text(label):
    assert to_block(label, "Fees are paid online only.") == Block(
        "text", "Fees are paid online only."
    )


def test_a_figure_title_is_a_caption():
    assert to_block("figure_title", "Figure 1. Pass rates") == Block(
        "caption", "Figure 1. Pass rates"
    )


def test_codes_are_put_right_in_text_and_tables():
    assert to_block("text", "IBAIA103 is first.").text == "1BAIA103 is first."
    table = to_block("table", "<fcel>Code<fcel>Date<nl><fcel>IBAIA103<fcel>04-01-2027<nl>")
    assert table == Block("table", "", grid([["Code", "Date"], ["1BAIA103", "04-01-2027"]]))


def test_codes_are_put_right_in_headings_captions_and_charts():
    assert to_block("paragraph_title", "IBAIA103").text == "1BAIA103"
    assert to_block("figure_title", "IBAIA103").text == "1BAIA103"
    assert to_block("chart", "Code | Passed\nIBAIA103 | 71%") == Block(
        "chart", "", grid([["Code", "Passed"], ["1BAIA103", "71%"]])
    )


def test_a_table_block_carries_every_header_row():
    table = to_block(
        "table", "<fcel>A<fcel>B<lcel><nl><ucel><fcel>x<fcel>y<nl><fcel>1<fcel>2<fcel>3<nl>"
    )
    assert table.table.filled() == [["A", "B", "B"], ["A", "x", "y"], ["1", "2", "3"]]
    assert table.table.header_rows == 2


def test_a_chart_line_with_a_missing_value_is_filled_up():
    chart = to_block("chart", "Year | Value\n2023")
    assert chart.table == grid([["Year", "Value"], ["2023", ""]])


def test_a_table_without_cells_is_kept_as_text():
    assert to_block("table", "Room A001") == Block("text", "Room A001")


def test_a_chart_has_one_row_per_line():
    chart = to_block("chart", "Year | Value\n2023 | 71%\n\n2024 | 78%")
    rows = [["Year", "Value"], ["2023", "71%"], ["2024", "78%"]]
    assert chart == Block("chart", "", grid(rows))


def test_an_image_has_no_text():
    assert to_block("image", "") == Block("image", "")
    assert to_block("image", "logo") == Block("image", "")


@pytest.mark.parametrize(("label", "text"), [("number", "Page 2 of 2"), ("text", " \n ")])
def test_page_numbers_and_empty_regions_are_dropped(label, text):
    assert to_block(label, text) is None


def test_a_region_inside_another_is_dropped():
    table = Region("table", (100, 100, 900, 900), 0.6)
    inside = Region("text", (200, 200, 400, 300), 0.9)
    beside = Region("text", (100, 910, 900, 950), 0.5)
    assert keep_regions([inside, table, beside]) == [table, beside]


def test_of_two_regions_on_the_same_place_the_surer_one_stays():
    chart = Region("chart", (100, 100, 900, 900), 0.8)
    image = Region("image", (105, 100, 900, 895), 0.5)
    assert keep_regions([image, chart]) == [chart]
    assert keep_regions([chart, image]) == [chart]


def test_regions_that_only_touch_both_stay():
    upper = Region("text", (100, 100, 900, 300), 0.9)
    lower = Region("text", (100, 250, 900, 500), 0.9)
    assert keep_regions([upper, lower]) == [upper, lower]


def test_a_region_must_lie_mostly_inside_to_be_dropped():
    page = Region("table", (0, 0, 1000, 500), 0.5)
    mostly = Region("text", (0, 415, 100, 515), 0.9)
    partly = Region("text", (200, 425, 300, 525), 0.9)
    assert keep_regions([page, mostly, partly]) == [page, partly]


def test_regions_that_share_three_quarters_both_stay():
    one = Region("text", (0, 0, 100, 100), 0.9)
    other = Region("text", (25, 0, 125, 100), 0.5)
    assert keep_regions([one, other]) == [one, other]


def test_regions_keep_the_order_they_came_in():
    lower = Region("text", (0, 600, 900, 700), 0.5)
    upper = Region("text", (0, 100, 900, 200), 0.9)
    middle = Region("text", (0, 300, 900, 400), 0.7)
    assert keep_regions([lower, upper, middle]) == [lower, upper, middle]


def test_an_image_never_hides_what_lies_inside_it():
    image = Region("image", (0, 0, 1000, 1000), 0.95)
    text = Region("text", (100, 100, 400, 200), 0.5)
    table = Region("table", (100, 300, 900, 900), 0.6)
    assert keep_regions([image, text, table]) == [image, text, table]
    assert keep_regions([text, image]) == [text, image]
    surer = Region("image", (100, 100, 900, 900), 0.9)
    chart = Region("chart", (100, 100, 900, 900), 0.5)
    assert keep_regions([surer, chart]) == [surer, chart]
