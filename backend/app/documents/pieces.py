import re
from collections.abc import Callable
from dataclasses import dataclass

from app.adapters.ports import Block
from app.audience import ALL

BLANK = "not given"
WRITTEN_BLANK = re.compile(rf": {BLANK}(?=[;.]|$)", re.MULTILINE)
DATE = re.compile(r"\d{2}-\d{2}-\d{4}")
SUBJECT_CODE = re.compile(r"[A-Z][A-Z*]+\d{3}")
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}
ROMAN_WORD = re.compile(rf"\b({'|'.join(sorted(ROMAN, key=len, reverse=True))})\b")
LONE_STAR = re.compile(r"(?<!\*)\*(?!\*)")
SENTENCE_ENDINGS = (".", "?", "!")
SENTENCE_END = re.compile(rf"(?<=[{re.escape(''.join(SENTENCE_ENDINGS))}]) ")
TIMETABLE_CATEGORY = "Timetable and hall ticket"
MAX_PIECE_TOKENS = 400
SHORT_SPELLING_LEN = 3
HEADING_MAX_WORDS = 8
HEADING_BAD_ENDINGS = (*SENTENCE_ENDINGS, ":", ",", ";")
BULLETS = ("•", "●", "▪", "◦", "-", "–", "*")
MIN_LEADING_WORDS = 20

type Section = tuple[str | None, list[str]]


@dataclass
class PieceDraft:
    text: str
    page_no: int
    scheme: str | None
    semester: str | None
    branch: str | None
    category: str | None
    block: int | None = None


def _paragraphs(text: str) -> list[list[str]]:
    paragraphs: list[list[str]] = [[]]
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = line.strip()
        if line:
            paragraphs[-1].append(line)
        elif paragraphs[-1]:
            paragraphs.append([])
    return [lines for lines in paragraphs if lines]


def has_heading_shape(line: str) -> bool:
    return (
        len(line.split()) <= HEADING_MAX_WORDS
        and not line[0].islower()
        and not line.startswith(BULLETS)
        and not line.endswith(HEADING_BAD_ENDINGS)
    )


def _is_heading(lines: list[str], i: int) -> bool:
    if not has_heading_shape(lines[i]):
        return False
    if len(lines) == 1:
        return True
    return (
        i < len(lines) - 1
        and not lines[i + 1][0].islower()
        and (i == 0 or lines[i - 1].endswith(SENTENCE_ENDINGS))
    )


def find_sections(text: str) -> list[Section]:
    sections: list[Section] = [(None, [])]
    for lines in _paragraphs(text):
        start = 0
        for i, line in enumerate(lines):
            if _is_heading(lines, i):
                if i > start:
                    sections[-1][1].append(" ".join(lines[start:i]))
                sections.append((line, []))
                start = i + 1
        if start < len(lines):
            sections[-1][1].append(" ".join(lines[start:]))
    return sections


def text_blocks(text: str) -> list[Block]:
    blocks = []
    for heading, paragraphs in find_sections(text):
        if heading:
            blocks.append(Block("heading", heading))
        blocks += [Block("text", paragraph) for paragraph in paragraphs]
    return blocks


def _join_short_leading(sections: list[Section]) -> list[Section]:
    if len(sections) < 2 or sections[0][0] is not None:
        return sections
    leading = sections[0][1]
    if sum(len(paragraph.split()) for paragraph in leading) >= MIN_LEADING_WORDS:
        return sections
    heading, paragraphs = sections[1]
    return [(heading, leading + paragraphs), *sections[2:]]


def _within(top: str, count: Callable[[str], int], max_tokens: int) -> Callable[[str], bool]:
    return lambda body: count(top + body) <= max_tokens


def _pack(units: list[str], joiner: str, fits: Callable[[str], bool]) -> list[str]:
    packs: list[str] = []
    for unit in units:
        if packs and fits(longer := f"{packs[-1]}{joiner}{unit}"):
            packs[-1] = longer
        else:
            packs.append(unit)
    return packs


def _cut(paragraph: str, fits: Callable[[str], bool]) -> list[str]:
    if fits(paragraph):
        return [paragraph]
    sentences = []
    for sentence in SENTENCE_END.split(paragraph):
        sentences += [sentence] if fits(sentence) else _pack(sentence.split(), " ", fits)
    return _pack(sentences, " ", fits)


def split_sections(
    title: str,
    sections: list[Section],
    count: Callable[[str], int],
    max_tokens: int = MAX_PIECE_TOKENS,
) -> list[str]:
    pieces = []
    for heading, paragraphs in _join_short_leading(sections):
        top = f"{title}\n{heading}\n\n" if heading else f"{title}\n\n"
        fits = _within(top, count, max_tokens)
        units = [unit for paragraph in paragraphs for unit in _cut(paragraph, fits)]
        pieces += [top + body for body in _pack(units, "\n\n", fits)]
    return pieces


def _column_name(header: list[list[str]], col: int) -> str:
    cells = [" ".join(row[col].split()) for row in header]
    return ", ".join(dict.fromkeys(cell for cell in cells if cell))


def row_sentences(rows: list[list[str]], header_rows: int) -> list[str]:
    header, data = rows[:header_rows], rows[header_rows:]
    if not data:
        header, data = [], rows
    sentences = []
    for row in data:
        values = [" ".join(cell.split()) for cell in row]
        if not any(values):
            continue
        parts = []
        for col, value in enumerate(values):
            if name := _column_name(header, col):
                parts.append(f"{name}: {value or BLANK}")
            elif value:
                parts.append(value)
        sentences.append("; ".join(parts).rstrip(".") + ".")
    return sentences


def has_blank(text: str) -> bool:
    return WRITTEN_BLANK.search(text) is not None


def label_pieces(
    texts: list[str], page_no: int, scheme: str, semester: str, spellings: dict[str, list[str]]
) -> list[PieceDraft]:
    return [
        PieceDraft(text, page_no, scheme, semester, suggest_branch(text, spellings), None)
        for text in texts
    ]


def _items(cell: str) -> list[str]:
    items = []
    for part in cell.split("/"):
        item = LONE_STAR.sub("", part.strip().replace(" ", ""))
        if re.search(r"[A-Za-z]|\*\*", item) and len(re.findall(r"\d", item)) >= 2:
            items.append(item)
    return items


def _semester(header: str) -> str | None:
    found = set(ROMAN_WORD.findall(header))
    return str(ROMAN[found.pop()]) if len(found) == 1 else None


def _scheme(header: str, schemes: list[str]) -> str | None:
    pattern = "|".join(re.escape(scheme) for scheme in schemes)
    match = re.search(rf"\b({pattern})\b", header)
    return match.group(1) if match else None


def _first_data_row(rows: list[list[str]]) -> int | None:
    first = next((i for i, row in enumerate(rows) if DATE.search(row[0])), None)
    while first and any(SUBJECT_CODE.search(cell) for cell in rows[first - 1][1:]):
        first -= 1
    return first


def _header_rows(rows: list[list[str]], first_data_row: int) -> list[list[str]]:
    return rows[: max(first_data_row - 1, 0)]


def is_grid(rows: list[list[str]], schemes: list[str]) -> bool:
    first = _first_data_row(rows)
    if first is None:
        return False
    header_rows = _header_rows(rows, first)
    headers = (
        " ".join(row[col] for row in header_rows if row[col] != row[0])
        for col in range(1, len(rows[0]))
    )
    return any(_scheme(header, schemes) or _semester(header) for header in headers)


def _named(items: list[str], names: dict[str, str]) -> list[str]:
    return [f"{item} {names[item]}" if names.get(item) else item for item in items]


def _full_line(date: str, time: str, exams: list[str]) -> str:
    line = f"Date: {date}; Time: {time if time.strip() else BLANK}; Exam: {', '.join(exams)}"
    return " ".join(line.split())


def table_pieces(
    title: str,
    rows: list[list[str]],
    page_no: int,
    branches: list[str],
    subjects: dict[tuple[str, str], str],
    schemes: list[str],
    count: Callable[[str], int],
    max_tokens: int = MAX_PIECE_TOKENS,
) -> list[PieceDraft]:
    first = _first_data_row(rows)
    if first is None:
        return []
    data = rows[first:]
    time_row = rows[first - 1] if first else [""] * len(rows[0])
    pieces = []
    for col in range(1, len(rows[0])):
        header = " ".join(row[col] for row in _header_rows(rows, first))
        scheme = _scheme(header, schemes)
        names = {code: name for (key, code), name in subjects.items() if key == scheme}
        semester = _semester(header)
        dated = [(row[0] if row[0].strip() else BLANK, _items(row[col])) for row in data]
        dated = [(date, items) for date, items in dated if items]
        if not dated:
            continue
        blank_date = any(date == BLANK for date, _ in dated)
        shared = any("**" in item for _, items in dated for item in items)
        for branch in branches if shared else [ALL]:
            label = "all branches" if branch == ALL else branch
            top = (
                f"{title}\nB.E. {scheme or 'unknown'} scheme, semester {semester or 'unknown'}, "
                f"{label}. Exam time: {time_row[col]}.\n"
            )
            lines = []
            for date, items in dated:
                codes = [item.replace("**", branch) for item in items] if shared else items
                exams = _named(codes, names)
                lines.append(
                    _full_line(date, time_row[col], exams)
                    if blank_date
                    else f"{date}: {'; '.join(exams)}"
                )
            pieces += [
                PieceDraft(top + body, page_no, scheme, semester, branch, TIMETABLE_CATEGORY)
                for body in _pack(lines, "\n", _within(top, count, max_tokens))
            ]
    return pieces


def suggest_branch(text: str, spellings: dict[str, list[str]]) -> str | None:
    found = set()
    for code, words in spellings.items():
        for word in words:
            if len(word) <= SHORT_SPELLING_LEN:
                match = re.search(rf"\b{re.escape(word.upper())}\b", text)
            else:
                match = re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE)
            if match:
                found.add(code)
    return found.pop() if len(found) == 1 else None
