from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from psycopg import Error

router = APIRouter()


@router.get("/api/health")
def health(request: Request) -> JSONResponse:
    try:
        with request.app.state.pool.connection() as conn:
            conn.execute("select 1")
    except Error:
        return JSONResponse({"status": "error", "database": "down"}, status_code=503)
    return JSONResponse({"status": "ok", "database": "ok"})
