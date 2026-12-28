import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from difflib import get_close_matches
from functools import partial

from app.adapters.ports import Block, Page, TextBox
from app.documents.blocks import AREA_SCALE

TOKEN = re.compile(r"\S+")
LIST_MARKS = ("•", "-", "–", "*")
LIST_START = re.compile(rf"([{re.escape(''.join(LIST_MARKS))}])\s")
MIN_RUN_LETTERS = 4
MIN_CLOSENESS = 0.8

type FindWord = Callable[[str, list[str]], str | None]


@dataclass
class _Matching:
    tokens: list[str]
    open_tokens: dict[int, str]
    open_words: dict[int, str]
    doubtful: set[int] = field(default_factory=set)


def _letters(text: str) -> str:
    return "".join(character for character in text.lower() if character.isalnum())


def _equal(token: str, words: list[str]) -> str | None:
    return token if token in words else None


def _same_letters(token: str, words: list[str]) -> str | None:
    letters = _letters(token)
    return next((word for word in words if letters and _letters(word) == letters), None)


def _close(block_words: list[str], token: str, words: list[str]) -> str | None:
    if not _letters(token) or token in block_words:
        return None
    return next(iter(get_close_matches(token, words, 1, MIN_CLOSENESS)), None)


def _keeps_digits(token: str, word: str) -> bool:
    word_digits = iter([character for character in word if character.isdigit()])
    return all(character in word_digits for character in token if character.isdigit())


def _use_words(match: _Matching, find: FindWord) -> None:
    for index, token in list(match.open_tokens.items()):
        found = find(token, list(match.open_words.values()))
        if found is not None:
            match.tokens[index] = found
            if not _keeps_digits(token, found):
                match.doubtful.add(index)
            del match.open_tokens[index]
            del match.open_words[next(i for i, word in match.open_words.items() if word == found)]


def _find_run(whole: str, parts: dict[int, str]) -> list[int]:
    letters = _letters(whole)
    if len(letters) < MIN_RUN_LETTERS:
        return []
    indexes = list(parts)
    for start in range(len(indexes)):
        joined = ""
        for end in range(start, len(indexes)):
            joined += _letters(parts[indexes[end]])
            if joined == letters:
                return indexes[start : end + 1]
            if not letters.startswith(joined):
                break
    return []


def _use_runs(wholes: dict[int, str], parts: dict[int, str]) -> None:
    for index, whole in list(wholes.items()):
        run = _find_run(whole, parts)
        if run:
            del wholes[index]
            for part in run:
                del parts[part]


def _match(tokens: list[str], words: list[str]) -> _Matching:
    match = _Matching(list(tokens), dict(enumerate(tokens)), dict(enumerate(words)))
    _use_words(match, _equal)
    _use_words(match, _same_letters)
    _use_runs(match.open_tokens, match.open_words)
    _use_runs(match.open_words, match.open_tokens)
    _use_words(match, partial(_close, words))
    return match


def _put_tokens(text: str, tokens: list[str]) -> str:
    following = iter(tokens)
    return TOKEN.sub(lambda _: next(following), text)


def _correct_text(block: Block, words: list[str]) -> Block:
    match = _match(TOKEN.findall(block.text), words)
    same_letters = sorted(_letters("".join(match.tokens))) == sorted(_letters("".join(words)))
    if same_letters and not match.doubtful:
        return replace(block, text=_put_tokens(block.text, match.tokens))
    text = " ".join(words)
    mark = LIST_START.match(block.text)
    if mark and not text.startswith(LIST_MARKS):
        text = f"{mark.group(1)} {text}"
    return replace(block, text=text)


def _correct_table(block: Block, words: list[str]) -> tuple[Block, list[int]]:
    found = [TOKEN.findall(cell.text) for cell in block.table.cells]
    match = _match([token for cell in found for token in cell], words)
    unmatched = {index for index, token in match.open_tokens.items() if _letters(token)}
    unused = [index for index, word in match.open_words.items() if _letters(word)]
    not_sure = unmatched | match.doubtful
    cells = []
    start = 0
    for cell, cell_tokens in zip(block.table.cells, found, strict=True):
        end = start + len(cell_tokens)
        unsure = cell.unsure or not not_sure.isdisjoint(range(start, end))
        text = _put_tokens(cell.text, match.tokens[start:end])
        cells.append(replace(cell, text=text, unsure=unsure))
        start = end
    return replace(block, table=replace(block.table, cells=tuple(cells))), unused


def _holder(blocks: list[Block], word: TextBox, width: int, height: int) -> int | None:
    x = (word.x0 + word.x1) / 2 * AREA_SCALE / width
    y = (word.y0 + word.y1) / 2 * AREA_SCALE / height
    sizes = {}
    for index, block in enumerate(blocks):
        if block.kind == "image" or block.area is None:
            continue
        left, top, right, bottom = block.area
        if left <= x <= right and top <= y <= bottom:
            sizes[index] = (right - left) * (bottom - top)
    return min(sizes, key=sizes.__getitem__, default=None)


def _left_over_block(words: list[TextBox], width: int, height: int) -> Block:
    area = (
        round(min(word.x0 for word in words) * AREA_SCALE / width),
        round(min(word.y0 for word in words) * AREA_SCALE / height),
        round(max(word.x1 for word in words) * AREA_SCALE / width),
        round(max(word.y1 for word in words) * AREA_SCALE / height),
    )
    return Block("text", " ".join(word.text for word in words), area=area)


def with_letters(blocks: list[Block], page: Page) -> list[Block]:
    height, width = page.image.shape[:2]
    held: list[list[int]] = [[] for _ in blocks]
    outside: list[int] = []
    for index, word in enumerate(page.words):
        holder = _holder(blocks, word, width, height)
        (outside if holder is None else held[holder]).append(index)

    corrected = []
    unused: list[int] = []
    for block, indexes in zip(blocks, held, strict=True):
        words = [page.words[index].text for index in indexes]
        if words and block.table:
            block, block_unused = _correct_table(block, words)
            unused += [indexes[position] for position in block_unused]
        elif words:
            block = _correct_text(block, words)
        corrected.append(block)

    left_over = [
        page.words[index] for index in sorted(outside + unused) if _letters(page.words[index].text)
    ]
    page_number = len(left_over) == 1 and not unused and left_over[0].text.isdigit()
    if left_over and not page_number:
        corrected.append(_left_over_block(left_over, width, height))
    return corrected
