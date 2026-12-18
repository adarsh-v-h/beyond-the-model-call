import re
from dataclasses import dataclass

from app.audience import ALL

DATE = re.compile(r"\d{2}-\d{2}-\d{4}")
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}
ROMAN_WORD = re.compile(rf"\b({'|'.join(sorted(ROMAN, key=len, reverse=True))})\b")
LONE_STAR = re.compile(r"(?<!\*)\*(?!\*)")
SENTENCE_END = re.compile(r"(?<=[.?!]) ")
TIMETABLE_CATEGORY = "Timetable and hall ticket"
MAX_PIECE_WORDS = 300
SHORT_SPELLING_LEN = 3
HEADING_MAX_WORDS = 8


@dataclass
class PieceDraft:
    text: str
    page_no: int
    scheme: str | None
    semester: str | None
    branch: str | None
    category: str | None


def _paragraphs(text: str) -> list[list[str]]:
    paragraphs: list[list[str]] = [[]]
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = line.strip()
        if line:
            paragraphs[-1].append(line)
        elif paragraphs[-1]:
            paragraphs.append([])
    return [lines for lines in paragraphs if lines]


def _is_heading(lines: list[str]) -> bool:
    return (
        len(lines) == 1
        and len(lines[0].split()) <= HEADING_MAX_WORDS
        and not lines[0].endswith((".", ":", ","))
    )


def _starts_section(lines: list[str], i: int) -> bool:
    line = lines[i]
    return (
        0 < i < len(lines) - 1
        and lines[i - 1].endswith((".", "?", "!"))
        and len(line.split()) <= 8
        and not line.endswith((".", ":", ",", ";", "?", "!"))
    )


def _pack(units: list[str], max_words: int, joiner: str) -> list[str]:
    packs: list[list[str]] = []
    count = 0
    for unit in units:
        words = len(unit.split())
        if packs and count + words <= max_words:
            packs[-1].append(unit)
            count += words
        else:
            packs.append([unit])
            count = words
    return [joiner.join(pack) for pack in packs]


def _cut(paragraph: str, max_words: int) -> list[str]:
    if len(paragraph.split()) <= max_words:
        return [paragraph]
    sentences = []
    for sentence in SENTENCE_END.split(paragraph):
        words = sentence.split()
        sentences += [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]
    return _pack(sentences, max_words, " ")


def split_text(title: str, text: str, max_words: int = MAX_PIECE_WORDS) -> list[str]:
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    for lines in _paragraphs(text):
        if _is_heading(lines):
            sections.append((lines[0], []))
            continue
        start = 0
        for i in range(1, len(lines)):
            if _starts_section(lines, i):
                sections[-1][1].extend(_cut(" ".join(lines[start:i]), max_words))
                sections.append((lines[i], []))
                start = i + 1
        sections[-1][1].extend(_cut(" ".join(lines[start:]), max_words))
    pieces = []
    for heading, units in sections:
        top = f"{title}\n{heading}" if heading else title
        pieces += [f"{top}\n\n{body}" for body in _pack(units, max_words, "\n\n")]
    return pieces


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


def _line(date: str, items: list[str], names: dict[str, str]) -> str:
    named = [f"{item} {names[item]}" if names.get(item) else item for item in items]
    return f"{date}: {'; '.join(named)}"


def table_pieces(
    title: str,
    rows: list[list[str]],
    page_no: int,
    branches: list[str],
    subjects: dict[tuple[str, str], str],
    schemes: list[str],
) -> list[PieceDraft]:
    first = next((i for i, row in enumerate(rows) if DATE.search(row[0])), None)
    if first is None:
        return []
    data = rows[first:]
    time_row = rows[first - 1] if first else [""] * len(rows[0])
    pieces = []
    for col in range(1, len(rows[0])):
        header = " ".join(row[col] for row in rows[: max(first - 1, 0)])
        scheme = _scheme(header, schemes)
        names = {code: name for (key, code), name in subjects.items() if key == scheme}
        semester = _semester(header)
        dated = [(row[0], _items(row[col])) for row in data]
        dated = [(date, items) for date, items in dated if items]
        if not dated:
            continue
        shared = any("**" in item for _, items in dated for item in items)
        for branch in branches if shared else [ALL]:
            label = "all branches" if branch == ALL else branch
            lines = [
                title,
                f"B.E. {scheme or 'unknown'} scheme, semester {semester or 'unknown'}, "
                f"{label}. Exam time: {time_row[col]}.",
            ]
            for date, items in dated:
                codes = [item.replace("**", branch) for item in items] if shared else items
                lines.append(_line(date, codes, names))
            pieces.append(
                PieceDraft("\n".join(lines), page_no, scheme, semester, branch, TIMETABLE_CATEGORY)
            )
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
