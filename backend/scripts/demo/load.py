import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from pathlib import Path

import httpx
import pypdfium2 as pdfium

from app.audience import ALL, Audience
from app.settings import Settings
from scripts.client import TIMEOUT_SECONDS, default_url
from scripts.demo.documents import DemoDocument, read_all, to_pdf

TIMETABLE_PAGES = 6
TIMETABLE_TITLE = f"B.E. time table, December 2026 to January 2027 (pages 1 to {TIMETABLE_PAGES})"
TIMETABLE_ISSUED_ON = date(2026, 11, 20)


@dataclass(frozen=True)
class Item:
    name: str
    make_pdf: Callable[[], bytes]
    title: str
    issued_on: date
    audience: Audience
    replaces: str | None
    is_sample: bool


def _json(response) -> dict | list:
    if not 200 <= response.status_code < 300:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise RuntimeError(f"{response.status_code} {detail}")
    return response.json()


def _actions(pieces: list[dict], replaces: str | None) -> list[dict]:
    actions = []
    for piece in pieces:
        target = next(
            (m["id"] for m in piece["matches"] if replaces and m["document_title"] == replaces),
            None,
        )
        actions.append(
            {"chunk_id": piece["id"], "action": "replace", "target_id": target}
            if target is not None
            else {"chunk_id": piece["id"], "action": "add"}
        )
    return actions


def label_fixes(piece: dict, scheme: str, semester: str, branch: str) -> dict:
    document = {"scheme": scheme, "semester": semester, "branch": branch}
    return {key: value for key, value in document.items() if piece[key] is None}


def _finish(client, document_id: int, item: Item) -> int:
    document = _json(client.get(f"/api/admin/documents/{document_id}"))
    pending = [piece for piece in document["pieces"] if piece["status"] == "pending"]
    audience = item.audience
    for piece in pending:
        fixes = label_fixes(piece, audience.scheme, audience.semester, audience.branch)
        if fixes:
            _json(client.patch(f"/api/admin/chunks/{piece['id']}", json=fixes))
    actions = _actions(pending, item.replaces)
    _json(client.post(f"/api/admin/documents/{document_id}/approve", json={"actions": actions}))
    replaced = sum(action["action"] == "replace" for action in actions)
    print(f"{item.title}: {len(actions)} pieces, {len(actions) - replaced} add, {replaced} replace")
    return document_id


def _upload(client, item: Item) -> int:
    audience = item.audience
    form = {
        "title": item.title,
        "issued_on": item.issued_on.isoformat(),
        "scheme": audience.scheme,
        "semester": audience.semester,
        "is_sample": str(item.is_sample).lower(),
    }
    files = {"file": (item.name, item.make_pdf(), "application/pdf")}
    return _json(client.post("/api/admin/documents", data=form, files=files))["id"]


def _first_pages(path: Path) -> bytes:
    source = pdfium.PdfDocument(path)
    cut = pdfium.PdfDocument.new()
    cut.import_pages(source, list(range(min(TIMETABLE_PAGES, len(source)))))
    buffer = BytesIO()
    cut.save(buffer)
    return buffer.getvalue()


def _items(documents: list[DemoDocument], timetable: Path | None) -> list[Item]:
    items = []
    if timetable is not None:
        everyone = Audience(ALL, ALL, ALL)
        items.append(
            Item(
                timetable.name,
                lambda: _first_pages(timetable),
                TIMETABLE_TITLE,
                TIMETABLE_ISSUED_ON,
                everyone,
                None,
                False,
            )
        )
    for document in documents:
        audience = Audience(document.scheme, document.semester, document.branch)
        items.append(
            Item(
                f"{document.path.stem}.pdf",
                lambda document=document: to_pdf(document),
                document.title,
                document.issued_on,
                audience,
                document.replaces,
                True,
            )
        )
    return items


def load(client, documents: list[DemoDocument], timetable: Path | None) -> list[int]:
    rows = _json(client.get("/api/admin/documents"))
    settled = {row["title"] for row in rows if row["status"] in ("approved", "withdrawn")}
    pending = {}
    for row in rows:
        if row["status"] == "pending":
            pending[row["title"]] = max(row["id"], pending.get(row["title"], 0))
    ids = []
    for item in _items(documents, timetable):
        if item.title in settled:
            continue
        document_id = pending.get(item.title) or _upload(client, item)
        ids.append(_finish(client, document_id, item))
    return ids


def main() -> None:
    parser = argparse.ArgumentParser(description="Load the demo documents through the admin API.")
    parser.add_argument("--url", default=None)
    parser.add_argument("--folder", type=Path, default=Path("../data/demo/documents"))
    parser.add_argument("--source", type=Path, default=Path("../data/source"))
    args = parser.parse_args()
    url = args.url or default_url(Settings())
    pdfs = sorted(args.source.glob("*.pdf"))
    timetable = pdfs[0] if len(pdfs) == 1 else None
    if timetable is None:
        print(f"timetable skipped: need exactly one PDF in {args.source}, found {len(pdfs)}")
    try:
        with httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS) as client:
            ids = load(client, read_all(args.folder), timetable)
    except RuntimeError as error:
        print(error)
        sys.exit(1)
    print(f"approved {len(ids)} documents")


if __name__ == "__main__":
    main()
