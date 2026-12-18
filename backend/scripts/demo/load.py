import argparse
import sys
from io import BytesIO
from pathlib import Path

import httpx
import pypdfium2 as pdfium

from scripts.demo.documents import DemoDocument, read_all, to_pdf

TIMETABLE_TITLE = "B.E. time table, December 2026 to January 2027 (pages 1 to 6)"
TIMETABLE_PAGES = 6


def _json(response) -> dict | list:
    if not 200 <= response.status_code < 300:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise RuntimeError(f"{response.status_code} {detail}")
    return response.json()


def _approved_titles(client) -> set[str]:
    rows = _json(client.get("/api/admin/documents"))
    return {row["title"] for row in rows if row["status"] == "approved"}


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


def _load_one(
    client,
    name: str,
    data: bytes,
    title: str,
    issued_on: str,
    scheme: str,
    semester: str,
    branch: str,
    replaces: str | None,
) -> int:
    form = {"title": title, "issued_on": issued_on, "scheme": scheme, "semester": semester}
    files = {"file": (name, data, "application/pdf")}
    uploaded = _json(client.post("/api/admin/documents", data=form, files=files))
    document_id = uploaded["id"]
    document = _json(client.get(f"/api/admin/documents/{document_id}"))
    pending = [piece for piece in document["pieces"] if piece["status"] == "pending"]
    for piece in pending:
        fixes = label_fixes(piece, scheme, semester, branch)
        if fixes:
            _json(client.patch(f"/api/admin/chunks/{piece['id']}", json=fixes))
    actions = _actions(pending, replaces)
    _json(client.post(f"/api/admin/documents/{document_id}/approve", json={"actions": actions}))
    replaced = sum(action["action"] == "replace" for action in actions)
    print(f"{title}: {len(actions)} pieces, {len(actions) - replaced} add, {replaced} replace")
    return document_id


def _first_pages(path: Path) -> bytes:
    source = pdfium.PdfDocument(path)
    cut = pdfium.PdfDocument.new()
    cut.import_pages(source, list(range(min(TIMETABLE_PAGES, len(source)))))
    buffer = BytesIO()
    cut.save(buffer)
    return buffer.getvalue()


def load(client, documents: list[DemoDocument], timetable: Path | None) -> list[int]:
    done = _approved_titles(client)
    ids = []
    if timetable is not None and TIMETABLE_TITLE not in done:
        ids.append(
            _load_one(
                client,
                timetable.name,
                _first_pages(timetable),
                TIMETABLE_TITLE,
                "2026-11-20",
                "all",
                "all",
                "all",
                None,
            )
        )
    for document in documents:
        if document.title in done:
            continue
        ids.append(
            _load_one(
                client,
                f"{document.path.stem}.pdf",
                to_pdf(document),
                document.title,
                document.issued_on.isoformat(),
                document.scheme,
                document.semester,
                document.branch,
                document.replaces,
            )
        )
    return ids


def main() -> None:
    parser = argparse.ArgumentParser(description="Load the demo documents through the admin API.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--folder", type=Path, default=Path("../data/demo/documents"))
    parser.add_argument("--source", type=Path, default=Path("../data/source"))
    args = parser.parse_args()
    pdfs = sorted(args.source.glob("*.pdf"))
    timetable = pdfs[0] if len(pdfs) == 1 else None
    if timetable is None:
        print(f"timetable skipped: need exactly one PDF in {args.source}, found {len(pdfs)}")
    try:
        with httpx.Client(base_url=args.url, timeout=300) as client:
            ids = load(client, read_all(args.folder), timetable)
    except RuntimeError as error:
        print(error)
        sys.exit(1)
    print(f"approved {len(ids)} documents")


if __name__ == "__main__":
    main()
