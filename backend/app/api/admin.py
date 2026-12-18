from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from psycopg import Connection
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.adapters.ports import UnsupportedFile
from app.audience import ALL
from app.config import Config
from app.documents.approve import Action, ApprovalError, ApproveResult, approve, withdraw
from app.documents.ingest import ingest

BYTES_PER_MB = 1024 * 1024
MAX_UPLOAD_BYTES = 20 * BYTES_PER_MB
END_OF_DAY_INDIA = time(23, 59, 59, tzinfo=timezone(timedelta(hours=5, minutes=30)))
PIECE_KEYS = ("id", "page_no", "text", "scheme", "semester", "branch", "category", "status")
MATCH_KEYS = ("id", "document_title", "text", "scheme", "semester", "branch", "similarity")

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


def _matches(conn: Connection, config: Config, piece_id: int) -> list[dict]:
    rows = conn.execute(
        "select c.id, d.title, c.text, c.scheme, c.semester, c.branch, "
        "1 - (c.embedding <=> p.embedding) as similarity "
        "from chunks p join chunks c on c.document_id <> p.document_id "
        "and c.embedding_model = p.embedding_model join documents d on d.id = c.document_id "
        "where p.id = %s and c.status = 'approved' and 1 - (c.embedding <=> p.embedding) >= %s "
        "order by similarity desc, c.id limit 3",
        (piece_id, config.match_min),
    ).fetchall()
    return [dict(zip(MATCH_KEYS, (*row[:-1], round(row[-1], 3)), strict=True)) for row in rows]


def _piece(conn: Connection, config: Config, row: tuple) -> dict:
    return {**dict(zip(PIECE_KEYS, row, strict=True)), "matches": _matches(conn, config, row[0])}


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
        config = request.app.state.config
        return {
            **dict(zip(("id", "title", "issued_on", "status", "pages"), document, strict=True)),
            "pieces": [_piece(conn, config, piece) for piece in pieces],
        }


@router.get("/documents/{document_id}/pages/{number}")
def get_page(request: Request, document_id: int, number: int) -> Response:
    try:
        image = request.app.state.parts.file_store.load(
            f"documents/{document_id}/page-{number}.png"
        )
    except KeyError as error:
        raise HTTPException(404, "page not found") from error
    return Response(image, media_type="image/png")


@router.patch("/chunks/{chunk_id}")
def edit_piece(request: Request, chunk_id: int, edit: PieceEdit) -> dict:
    config = request.app.state.config
    _check_audience(config, edit.scheme, edit.semester)
    changes = edit.model_dump(exclude_unset=True)
    with request.app.state.pool.connection() as conn:
        status = conn.execute("select status from chunks where id = %s", (chunk_id,)).fetchone()
        if status is None:
            raise HTTPException(404, "piece not found")
        if status[0] != "pending":
            raise HTTPException(409, "only pending pieces can be edited")
        if (
            edit.branch not in (None, ALL)
            and not conn.execute(
                "select 1 from branches where code = %s", (edit.branch,)
            ).fetchone()
        ):
            raise HTTPException(422, "unknown branch")
        if (
            edit.category is not None
            and not conn.execute(
                "select 1 from categories where name = %s", (edit.category,)
            ).fetchone()
        ):
            raise HTTPException(422, "unknown category")
        if edit.valid_until is not None:
            changes["valid_until"] = datetime.combine(edit.valid_until, END_OF_DAY_INDIA)
        if edit.text is not None:
            embedder = request.app.state.parts.embedder
            changes["embedding"] = embedder.embed_passages([edit.text])[0]
            changes["embedding_model"] = embedder.model_name
        if changes:
            columns = ", ".join(f"{column} = %s" for column in changes)
            conn.execute(
                f"update chunks set {columns} where id = %s", (*changes.values(), chunk_id)
            )
        conn.commit()
        row = conn.execute(f"select {', '.join(PIECE_KEYS)} from chunks where id = %s", (chunk_id,))
        return _piece(conn, config, row.fetchone())


@router.post("/documents/{document_id}/approve")
def approve_document(request: Request, document_id: int, approval: Approval) -> dict:
    actions = [Action(item.chunk_id, item.action, item.target_id) for item in approval.actions]
    parts = request.app.state.parts
    with request.app.state.pool.connection() as conn:
        try:
            result = approve(conn, parts.embedder, request.app.state.config, document_id, actions)
        except ApprovalError as error:
            raise HTTPException(error.status, error.detail) from error
        conn.commit()
    return _result(result)


@router.post("/documents/{document_id}/withdraw")
def withdraw_document(request: Request, document_id: int) -> dict:
    with request.app.state.pool.connection() as conn:
        try:
            result = withdraw(conn, document_id)
        except ApprovalError as error:
            raise HTTPException(error.status, error.detail) from error
        conn.commit()
    return _result(result)
