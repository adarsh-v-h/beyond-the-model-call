from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from psycopg import Connection
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, field_validator

from app import event_log
from app.adapters.ports import UnsupportedFile
from app.api.audience import check_audience
from app.documents import review
from app.documents.approve import Action, ApproveResult, approve, restore, withdraw
from app.documents.blocks import document_blocks, load_image
from app.documents.cell_edits import CellEdit
from app.documents.errors import DocumentError, Problem
from app.documents.ingest import ingest
from app.documents.table_edits import edit_table

BYTES_PER_MB = 1024 * 1024
MAX_UPLOAD_BYTES = 20 * BYTES_PER_MB
MAX_CELL_LENGTH = 500
PROBLEM_STATUS = {Problem.NOT_FOUND: 404, Problem.CONFLICT: 409, Problem.INVALID: 422}
ANSWER_KEYS = (
    "id",
    "question_text",
    "answer_text",
    "scheme",
    "semester",
    "branch",
    "reports",
    "is_valid",
    "is_manual",
)
ANSWERS = (
    "select a.id, (select q.question_text from question_variants q where q.answer_id = a.id "
    "order by q.id limit 1), a.answer_text, a.scheme, a.semester, a.branch, "
    "(select count(*) from answer_reports r where r.answer_id = a.id) as reports, "
    "a.is_valid, a.is_manual from answers a"
)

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


def _only_true(value: bool) -> bool:
    if not value:
        raise ValueError("must be true")
    return value


type OnlyTrue = Annotated[StrictBool, AfterValidator(_only_true)]


class CellPlace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row: int = Field(ge=0, strict=True)
    column: int = Field(ge=0, strict=True)


class TextIn(CellPlace):
    text: str

    @field_validator("text")
    @classmethod
    def _one_line(cls, value: str) -> str:
        text = " ".join(value.split())
        if "\0" in text:
            raise ValueError("must not have a NUL character")
        if len(text) > MAX_CELL_LENGTH:
            raise ValueError(f"must have at most {MAX_CELL_LENGTH} characters")
        return text

    def to_edit(self) -> CellEdit:
        return CellEdit(self.row, self.column, "text", self.text)


class CheckedIn(CellPlace):
    checked: OnlyTrue

    def to_edit(self) -> CellEdit:
        return CellEdit(self.row, self.column, "checked")


class SplitIn(CellPlace):
    split: OnlyTrue

    def to_edit(self) -> CellEdit:
        return CellEdit(self.row, self.column, "split")


class BlockEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edits: list[TextIn | CheckedIn | SplitIn] = Field(min_length=1, max_length=500)


class ActionIn(BaseModel):
    chunk_id: int
    action: Literal["add", "replace", "update", "skip"]
    target_id: int | None = None


class Approval(BaseModel):
    actions: list[ActionIn]


class AnswerEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_text: str | None = Field(default=None, min_length=1, max_length=4000)
    is_valid: bool | None = None


@contextmanager
def _problems_as_http() -> Iterator[None]:
    try:
        yield
    except DocumentError as error:
        raise HTTPException(PROBLEM_STATUS[error.problem], error.detail) from error


@contextmanager
def _logged_refusals(
    request: Request, event_name: str, target_type: str, target_id: int | None = None
) -> Iterator[Connection]:
    pool = request.app.state.pool
    try:
        with _problems_as_http(), pool.connection() as conn, conn.transaction():
            yield conn
    except HTTPException as refusal:
        reason = {"reason": refusal.detail}
        with pool.connection() as conn:
            event_log.write(conn, event_name, "admin", target_type, target_id, reason, "failure")
            conn.commit()
        raise


def _result(result: ApproveResult) -> dict:
    return {"invalidated": sorted(result.invalidated), "blocked": sorted(result.blocked)}


def _cleared(result: ApproveResult) -> dict:
    return {"cleared": sorted(result.invalidated), "blocked": sorted(result.blocked)}


@router.post("/documents", status_code=201)
def upload(
    request: Request,
    file: UploadFile,
    title: Annotated[str, Form(min_length=1, max_length=200)],
    issued_on: Annotated[date, Form()],
    scheme: Annotated[str, Form()],
    semester: Annotated[str, Form()],
    is_sample: Annotated[bool, Form()] = False,
) -> dict:
    config = request.app.state.config
    check_audience(request, scheme, semester, None, allow_all=True)
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ("body", "file"),
                    "msg": f"file is larger than {MAX_UPLOAD_BYTES // BYTES_PER_MB} MB",
                    "input": file.filename,
                }
            ]
        )
    with _logged_refusals(request, "document.upload", "document") as conn:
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
                is_sample,
            )
        except UnsupportedFile as error:
            raise HTTPException(415, "unsupported file") from error
        pieces = conn.execute(
            "select count(*) from chunks where document_id = %s", (document_id,)
        ).fetchone()[0]
        details = {"title": title, "pieces": pieces}
        event_log.write(conn, "document.upload", "admin", "document", document_id, details)
    return {"id": document_id, "pieces": pieces}


@router.get("/documents")
def list_documents(request: Request) -> list[dict]:
    with request.app.state.pool.connection() as conn:
        rows = conn.execute(
            "select d.id, d.title, d.issued_on, d.uploaded_at, d.status, "
            "(select count(*) from chunks c where c.document_id = d.id), "
            "(select coalesce(sum(b.to_check), 0) from blocks b where b.document_id = d.id) "
            "from documents d order by d.uploaded_at desc, d.id desc"
        ).fetchall()
    keys = ("id", "title", "issued_on", "uploaded_at", "status", "pieces", "to_check")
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
            "blocks": document_blocks(conn, document_id),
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


@router.get("/blocks/{block_id}/image")
@_problems_as_http()
def get_block_image(request: Request, block_id: int) -> Response:
    with request.app.state.pool.connection() as conn:
        image = load_image(conn, request.app.state.parts.file_store, block_id)
    return Response(image, media_type="image/png")


@router.patch("/blocks/{block_id}")
def edit_block(request: Request, block_id: int, edit: BlockEdit) -> dict:
    edits = [item.to_edit() for item in edit.edits]
    embedder = request.app.state.parts.embedder
    with _logged_refusals(request, "table.edit", "block", block_id) as conn:
        reply, changes = edit_table(conn, embedder, request.app.state.config, block_id, edits)
        details = {"edits": [asdict(change) for change in changes]}
        event_log.write(conn, "table.edit", "admin", "block", block_id, details)
    return reply


@router.patch("/chunks/{chunk_id}")
def edit_piece(request: Request, chunk_id: int, edit: PieceEdit) -> dict:
    check_audience(request, edit.scheme, edit.semester, edit.branch, allow_all=True)
    values = edit.model_dump(exclude_unset=True)
    with _logged_refusals(request, "piece.edit", "piece", chunk_id) as conn:
        piece = review.edit_piece(
            conn,
            request.app.state.parts.embedder,
            request.app.state.config,
            chunk_id,
            values,
            request.app.state.parts.clock.now(),
        )
        details = {"fields": sorted(values)}
        event_log.write(conn, "piece.edit", "admin", "piece", chunk_id, details)
    return piece


@router.post("/documents/{document_id}/approve")
def approve_document(request: Request, document_id: int, approval: Approval) -> dict:
    actions = [Action(item.chunk_id, item.action, item.target_id) for item in approval.actions]
    parts = request.app.state.parts
    with _logged_refusals(request, "document.approve", "document", document_id) as conn:
        result = approve(conn, parts.embedder, request.app.state.config, document_id, actions)
        details = {
            "actions": Counter(item.action for item in actions),
            **_cleared(result),
            "answered": [{"id": id_, "question": text} for id_, text in result.answered],
        }
        event_log.write(conn, "document.approve", "admin", "document", document_id, details)
    request.app.state.cache.forget(result.invalidated | result.blocked)
    return _result(result)


@router.post("/documents/{document_id}/withdraw")
def withdraw_document(request: Request, document_id: int) -> dict:
    with _logged_refusals(request, "document.withdraw", "document", document_id) as conn:
        result = withdraw(conn, document_id)
        event_log.write(
            conn, "document.withdraw", "admin", "document", document_id, _cleared(result)
        )
    request.app.state.cache.forget(result.invalidated | result.blocked)
    return _result(result)


@router.post("/documents/{document_id}/restore")
def restore_document(request: Request, document_id: int) -> dict:
    with _logged_refusals(request, "document.restore", "document", document_id) as conn:
        reply = {"pieces": restore(conn, document_id)}
        event_log.write(conn, "document.restore", "admin", "document", document_id, reply)
    return reply


@router.get("/unanswered")
def list_unanswered(request: Request) -> list[dict]:
    with request.app.state.pool.connection() as conn:
        rows = conn.execute(
            "select u.id, u.question_text, u.scheme, u.semester, u.branch, u.category, "
            "u.asked_count from unanswered u order by u.asked_count desc, u.id"
        ).fetchall()
    keys = ("id", "question_text", "scheme", "semester", "branch", "category", "asked_count")
    return [dict(zip(keys, row, strict=True)) for row in rows]


@router.delete("/unanswered/{question_id}", status_code=204)
def remove_unanswered(request: Request, question_id: int) -> None:
    with request.app.state.pool.connection() as conn:
        removed = conn.execute(
            "delete from unanswered where id = %s returning asked_count", (question_id,)
        ).fetchone()
        if removed is None:
            raise HTTPException(404, "question not found")
        details = {"asked_count": removed[0]}
        event_log.write(conn, "unanswered.done", "admin", "question", question_id, details)
        conn.commit()


@router.get("/answers")
def list_answers(request: Request, reported: bool = False) -> list[dict]:
    query = (
        f"select * from ({ANSWERS}) x where reports > 0 order by reports desc, id"
        if reported
        else f"{ANSWERS} order by a.created_at desc, a.id desc"
    )
    with request.app.state.pool.connection() as conn:
        rows = conn.execute(query).fetchall()
    return [dict(zip(ANSWER_KEYS, row, strict=True)) for row in rows]


@router.patch("/answers/{answer_id}")
def edit_answer(request: Request, answer_id: int, edit: AnswerEdit) -> dict:
    if edit.answer_text is not None and edit.is_valid is not None:
        raise HTTPException(422, "send answer_text or is_valid, not both")
    with request.app.state.pool.connection() as conn:
        if conn.execute("select 1 from answers where id = %s", (answer_id,)).fetchone() is None:
            raise HTTPException(404, "answer not found")
        if edit.answer_text is not None:
            conn.execute(
                "update answers set answer_text = %s, is_manual = true, is_valid = true "
                "where id = %s",
                (edit.answer_text, answer_id),
            )
            event_log.write(conn, "answer.edit", "admin", "answer", answer_id, {})
        elif edit.is_valid is not None:
            if edit.is_valid:
                conn.execute(
                    "update answers set is_valid = is_manual or not exists ("
                    "select 1 from answer_sources s join chunks c on c.id = s.chunk_id "
                    "where s.answer_id = answers.id and c.status <> 'approved') where id = %s",
                    (answer_id,),
                )
            else:
                conn.execute("update answers set is_valid = false where id = %s", (answer_id,))
            event_name = "answer.mark_correct" if edit.is_valid else "answer.hide"
            event_log.write(conn, event_name, "admin", "answer", answer_id, {})
        if edit.answer_text is not None or edit.is_valid:
            conn.execute("delete from answer_reports where answer_id = %s", (answer_id,))
        conn.commit()
        row = conn.execute(f"{ANSWERS} where a.id = %s", (answer_id,)).fetchone()
    request.app.state.cache.forget([answer_id])
    return dict(zip(ANSWER_KEYS, row, strict=True))
