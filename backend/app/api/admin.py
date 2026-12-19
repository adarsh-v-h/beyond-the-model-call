from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response

from app.adapters.ports import UnsupportedFile
from app.audience import ALL
from app.documents.ingest import ingest

BYTES_PER_MB = 1024 * 1024
MAX_UPLOAD_BYTES = 20 * BYTES_PER_MB

router = APIRouter(prefix="/api/admin/documents")


def _invalid(field: str, message: str, value: object) -> RequestValidationError:
    return RequestValidationError(
        [{"type": "value_error", "loc": ("body", field), "msg": message, "input": value}]
    )


@router.post("", status_code=201)
def upload(
    request: Request,
    file: UploadFile,
    title: Annotated[str, Form(min_length=1, max_length=200)],
    issued_on: Annotated[date, Form()],
    scheme: Annotated[str, Form()],
    semester: Annotated[str, Form()],
) -> dict:
    config = request.app.state.config
    if scheme != ALL and scheme not in config.schemes:
        raise _invalid("scheme", "unknown scheme", scheme)
    if semester != ALL and not (semester.isdigit() and int(semester) in config.semesters):
        raise _invalid("semester", "unknown semester", semester)
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise _invalid(
            "file", f"file is larger than {MAX_UPLOAD_BYTES // BYTES_PER_MB} MB", file.filename
        )
    with request.app.state.pool.connection() as conn:
        try:
            document_id = ingest(
                conn,
                request.app.state.parts,
                config,
                data,
                file.filename or "",
                title,
                issued_on,
                "admin",
                scheme,
                semester,
            )
        except UnsupportedFile as error:
            raise HTTPException(415, "unsupported file") from error
        conn.commit()
        pieces = conn.execute(
            "select count(*) from chunks where document_id = %s", (document_id,)
        ).fetchone()[0]
    return {"id": document_id, "pieces": pieces}


@router.get("")
def list_documents(request: Request) -> list[dict]:
    with request.app.state.pool.connection() as conn:
        rows = conn.execute(
            "select d.id, d.title, d.issued_on, d.uploaded_at, d.status, count(c.id) "
            "from documents d left join chunks c on c.document_id = d.id "
            "group by d.id order by d.uploaded_at desc, d.id desc"
        ).fetchall()
    keys = ("id", "title", "issued_on", "uploaded_at", "status", "pieces")
    return [dict(zip(keys, row, strict=True)) for row in rows]


@router.get("/{document_id}")
def get_document(request: Request, document_id: int) -> dict:
    with request.app.state.pool.connection() as conn:
        document = conn.execute(
            "select id, title, issued_on, status, page_count from documents where id = %s",
            (document_id,),
        ).fetchone()
        if document is None:
            raise HTTPException(404, "document not found")
        pieces = conn.execute(
            "select id, page_no, text, scheme, semester, branch, category, status from chunks "
            "where document_id = %s order by page_no, id",
            (document_id,),
        ).fetchall()
    keys = ("id", "page_no", "text", "scheme", "semester", "branch", "category", "status")
    return {
        **dict(zip(("id", "title", "issued_on", "status", "pages"), document, strict=True)),
        "pieces": [dict(zip(keys, piece, strict=True)) for piece in pieces],
    }


@router.get("/{document_id}/pages/{number}")
def get_page(request: Request, document_id: int, number: int) -> Response:
    try:
        image = request.app.state.parts.file_store.load(
            f"documents/{document_id}/page-{number}.png"
        )
    except KeyError as error:
        raise HTTPException(404, "page not found") from error
    return Response(image, media_type="image/png")
