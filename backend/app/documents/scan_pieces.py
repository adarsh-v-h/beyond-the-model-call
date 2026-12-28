from collections.abc import Callable

from app.adapters.ports import Block
from app.documents.pieces import (
    PieceDraft,
    Section,
    label_pieces,
    row_sentences,
    split_sections,
    table_pieces,
)


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _chart_top(blocks: list[Block], position: int, heading: str | None) -> str | None:
    for neighbour in (position + 1, position - 1):
        if 0 <= neighbour < len(blocks) and blocks[neighbour].kind == "caption":
            return _one_line(blocks[neighbour].text)
    return heading


def scan_pieces(
    title: str,
    blocks: list[Block],
    page_no: int,
    scheme: str,
    semester: str,
    spellings: dict[str, list[str]],
    subjects: dict[tuple[str, str], str],
    schemes: list[str],
    count: Callable[[str], int],
) -> list[PieceDraft]:
    sections: list[Section] = [(None, [])]
    timetables: list[PieceDraft] = []
    charts: list[str] = []
    for position, block in enumerate(blocks):
        heading, paragraphs = sections[-1]
        if block.kind == "heading":
            sections.append((_one_line(block.text), []))
        elif block.kind in ("text", "caption"):
            if paragraph := _one_line(block.text):
                paragraphs.append(paragraph)
        elif block.kind == "table":
            dated = table_pieces(
                title, block.table.filled(), page_no, sorted(spellings), subjects, schemes, count
            )
            timetables += dated
            if not dated:
                paragraphs += row_sentences(block.table.filled(), block.table.header_rows)
        elif block.kind == "chart":
            section = (
                _chart_top(blocks, position, heading),
                row_sentences(block.table.filled(), block.table.header_rows),
            )
            charts += split_sections(title, [section], count)
    return [
        *label_pieces(split_sections(title, sections, count), page_no, scheme, semester, spellings),
        *timetables,
        *label_pieces(charts, page_no, scheme, semester, spellings),
    ]
