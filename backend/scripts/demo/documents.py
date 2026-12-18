from dataclasses import dataclass
from datetime import date
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

SAMPLE_LINE = "Sample document, made up for a college project demo."
MARGIN = 20 * mm
HEADER_OFFSET = 12 * mm
HEADER_FONT_SIZE = 8
HEADER_COLOR = colors.grey
KEYS = ("title", "issued_on", "scheme", "semester", "branch")


@dataclass(frozen=True)
class DemoDocument:
    path: Path
    title: str
    issued_on: date
    scheme: str
    semester: str
    branch: str
    replaces: str | None
    body: str


def read_document(path: Path) -> DemoDocument:
    def bad(problem: str) -> ValueError:
        return ValueError(f"{path.name}: {problem}")

    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise bad("front matter missing")
    values: dict[str, str] = {}
    for number, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            body = "".join(lines[number + 1 :])
            break
        if line.strip():
            key, separator, value = line.partition(":")
            if not separator:
                raise bad(f"bad front matter line {line.strip()!r}")
            values[key.strip()] = value.strip()
    else:
        raise bad("front matter is not closed")
    for key in KEYS:
        if not values.get(key):
            raise bad(f"missing key {key}")
    try:
        issued_on = date.fromisoformat(values["issued_on"])
    except ValueError as error:
        raise bad(f"bad date {values['issued_on']!r}") from error
    if body.split("\n", 1)[0] != SAMPLE_LINE:
        raise bad("body must start with the Sample line")
    return DemoDocument(
        path,
        values["title"],
        issued_on,
        values["scheme"],
        values["semester"],
        values["branch"],
        values.get("replaces") or None,
        body,
    )


def read_all(folder: Path) -> list[DemoDocument]:
    return [read_document(path) for path in sorted(folder.glob("*.md"))]


def _flowables(body: str) -> list:
    styles = getSampleStyleSheet()
    flowables: list = []
    paragraph: list[str] = []
    bullets: list[str] = []

    def flush() -> None:
        if paragraph:
            flowables.append(Paragraph(escape(" ".join(paragraph)), styles["BodyText"]))
            paragraph.clear()
        if bullets:
            items = [ListItem(Paragraph(escape(text), styles["BodyText"])) for text in bullets]
            flowables.append(ListFlowable(items, bulletType="bullet", start="•"))
            bullets.clear()

    for line in body.splitlines()[1:]:
        text = line.strip()
        if text.startswith("## "):
            flush()
            flowables.append(Paragraph(escape(text[3:]), styles["Heading2"]))
        elif text.startswith("# "):
            flush()
            flowables.append(Paragraph(escape(text[2:]), styles["Title"]))
        elif text.startswith("- "):
            if paragraph:
                flush()
            bullets.append(text[2:])
        elif text:
            if bullets:
                flush()
            paragraph.append(text)
        else:
            flush()
    flush()
    return flowables or [Spacer(1, 1)]


def to_pdf(document: DemoDocument) -> bytes:
    def header(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", HEADER_FONT_SIZE)
        canvas.setFillColor(HEADER_COLOR)
        canvas.drawString(MARGIN, A4[1] - HEADER_OFFSET, SAMPLE_LINE)
        canvas.restoreState()

    buffer = BytesIO()
    SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN
    ).build(_flowables(document.body), onFirstPage=header, onLaterPages=header)
    return buffer.getvalue()
