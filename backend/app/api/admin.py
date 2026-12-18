from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.adapters.ports import UnsupportedFile
from app.audience import ALL
from app.config import Config
from app.documents import review
from app.documents.approve import Action, ApproveResult, approve, withdraw
from app.documents.errors import DocumentError, Problem
from app.documents.ingest import ingest

BYTES_PER_MB = 1024 * 1024
MAX_UPLOAD_BYTES = 20 * BYTES_PER_MB
PROBLEM_STATUS = {Problem.NOT_FOUND: 404, Problem.CONFLICT: 409, Problem.INVALID: 422}

router = APIRouter(prefix="/api/admin")


class PieceEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, min_length=1, max_length=4000)
    scheme: str | None = None
    semester: str | None = None
    branch: str | None = None
    category: str | None = None
    valid_until: date | None = None

    @field_validator("text", "scheme", "semester", "branch", "category")
    @classmethod
    def _not_null(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("must not be null")
        return value


class ActionIn(BaseModel):
    chunk_id: int
    action: Literal["add", "replace", "update", "skip"]
    target_id: int | None = None


class Approval(BaseModel):
    actions: list[ActionIn]


@contextmanager
def _problems_as_http() -> Iterator[None]:
    try:
        yield
    except DocumentError as error:
        raise HTTPException(PROBLEM_STATUS[error.problem], error.detail) from error


def _invalid(field: str, message: str, value: object) -> RequestValidationError:
    return RequestValidationError(
        [{"type": "value_error", "loc": ("body", field), "msg": message, "input": value}]
    )


def _check_audience(config: Config, scheme: str | None, semester: str | None) -> None:
    if scheme is not None and scheme != ALL and scheme not in config.schemes:
        raise _invalid("scheme", "unknown scheme", scheme)
    if (
        semester is not None
        and semester != ALL
        and not (semester.isdigit() and int(semester) in config.semesters)
    ):
        raise _invalid("semester", "unknown semester", semester)


def _result(result: ApproveResult) -> dict:
    return {"invalidated": sorted(result.invalidated), "blocked": sorted(result.blocked)}


@router.post("/documents", status_code=201)
def upload(
    request: Request,
    file: UploadFile,
    title: Annotated[str, Form(min_length=1, max_length=200)],
    issued_on: Annotated[date, Form()],
    scheme: Annotated[str, Form()],
    semester: Annotated[str, Form()],
) -> dict:
    config = request.app.state.config
    _check_audience(config, scheme, semester)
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


@router.get("/documents")
def list_documents(request: Request) -> list[dict]:
    with request.app.state.pool.connection() as conn:
        rows = conn.execute(
            "select d.id, d.title, d.issued_on, d.uploaded_at, d.status, count(c.id) "
            "from documents d left join chunks c on c.document_id = d.id "
            "group by d.id order by d.uploaded_at desc, d.id desc"
        ).fetchall()
    keys = ("id", "title", "issued_on", "uploaded_at", "status", "pieces")
    return [dict(zip(keys, row, strict=True)) for row in rows]


@router.get("/documents/{document_id}")
@_problems_as_http()
def get_document(request: Request, document_id: int) -> dict:
    with request.app.state.pool.connection() as conn:
        document = conn.execute(
            "select id, title, issued_on, status, page_count from documents where id = %s",
            (document_id,),
        ).fetchone()
        if document is None:
            raise DocumentError(Problem.NOT_FOUND, "document not found")
        return {
            **dict(zip(("id", "title", "issued_on", "status", "pages"), document, strict=True)),
            "pieces": review.document_pieces(conn, request.app.state.config, document_id),
        }


@router.get("/documents/{document_id}/pages/{number}")
@_problems_as_http()
def get_page(request: Request, document_id: int, number: int) -> Response:
    try:
        image = request.app.state.parts.file_store.load(
            f"documents/{document_id}/page-{number}.png"
        )
    except KeyError as error:
        raise DocumentError(Problem.NOT_FOUND, "page not found") from error
    return Response(image, media_type="image/png")


@router.patch("/chunks/{chunk_id}")
@_problems_as_http()
def edit_piece(request: Request, chunk_id: int, edit: PieceEdit) -> dict:
    config = request.app.state.config
    _check_audience(config, edit.scheme, edit.semester)
    with request.app.state.pool.connection() as conn:
        piece = review.edit_piece(
            conn,
            request.app.state.parts.embedder,
            config,
            chunk_id,
            edit.model_dump(exclude_unset=True),
        )
        conn.commit()
    return piece


@router.post("/documents/{document_id}/approve")
@_problems_as_http()
def approve_document(request: Request, document_id: int, approval: Approval) -> dict:
    actions = [Action(item.chunk_id, item.action, item.target_id) for item in approval.actions]
    parts = request.app.state.parts
    with request.app.state.pool.connection() as conn:
        result = approve(conn, parts.embedder, request.app.state.config, document_id, actions)
        conn.commit()
    return _result(result)


@router.post("/documents/{document_id}/withdraw")
@_problems_as_http()
def withdraw_document(request: Request, document_id: int) -> dict:
    with request.app.state.pool.connection() as conn:
        result = withdraw(conn, document_id)
        conn.commit()
    return _result(result)
