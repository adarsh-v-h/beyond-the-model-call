from collections.abc import Callable
from dataclasses import replace
from typing import Literal

from app.adapters.ports import Block, Table
from app.documents.pieces import (
    PieceDraft,
    Section,
    has_heading_shape,
    is_grid,
    label_pieces,
    row_sentences,
    split_sections,
    table_pieces,
)

FIGURE_KINDS = ("table", "chart", "image")


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _starts_section(blocks: list[Block], index: int) -> bool:
    block = blocks[index]
    if block.kind != "caption":
        return block.kind == "heading"
    text = _one_line(block.text)
    return (
        bool(text)
        and has_heading_shape(text)
        and (index == 0 or blocks[index - 1].kind not in FIGURE_KINDS)
        and index + 1 < len(blocks)
        and blocks[index + 1].kind == "text"
    )


def block_title(blocks: list[Block], index: int) -> str | None:
    for neighbour in (index + 1, index - 1):
        if 0 <= neighbour < len(blocks) and blocks[neighbour].kind == "caption":
            return _one_line(blocks[neighbour].text)
    for before in range(index - 1, -1, -1):
        if _starts_section(blocks, before):
            return _one_line(blocks[before].text)
    return None


def table_drafts(
    title: str,
    kind: Literal["table", "chart"],
    table: Table,
    heading: str | None,
    position: int,
    page_no: int,
    scheme: str,
    semester: str,
    spellings: dict[str, list[str]],
    subjects: dict[tuple[str, str], str],
    schemes: list[str],
    count: Callable[[str], int],
) -> list[PieceDraft]:
    rows = table.filled()
    drafts: list[PieceDraft] = []
    if kind == "table" and is_grid(rows, schemes):
        drafts = table_pieces(title, rows, page_no, sorted(spellings), subjects, schemes, count)
    if not drafts:
        section = (heading, row_sentences(rows, table.header_rows))
        texts = split_sections(title, [section], count)
        drafts = label_pieces(texts, page_no, scheme, semester, spellings)
    return [replace(draft, block=position) for draft in drafts]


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
    drafts: dict[str, list[PieceDraft]] = {"table": [], "chart": []}
    for index, block in enumerate(blocks):
        if _starts_section(blocks, index):
            sections.append((_one_line(block.text), []))
        elif block.kind in ("text", "caption"):
            if paragraph := _one_line(block.text):
                sections[-1][1].append(paragraph)
        elif block.kind in ("table", "chart"):
            drafts[block.kind] += table_drafts(
                title,
                block.kind,
                block.table,
                block_title(blocks, index),
                index + 1,
                page_no,
                scheme,
                semester,
                spellings,
                subjects,
                schemes,
                count,
            )
    texts = split_sections(title, sections, count)
    return [
        *label_pieces(texts, page_no, scheme, semester, spellings),
        *drafts["table"],
        *drafts["chart"],
    ]
