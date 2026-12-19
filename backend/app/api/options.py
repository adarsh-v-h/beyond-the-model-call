from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/api/options")
def options(request: Request) -> dict:
    config = request.app.state.config
    with request.app.state.pool.connection() as conn:
        rows = conn.execute("select code, name from branches order by code").fetchall()
        categories = conn.execute("select name from categories order by name").fetchall()
    return {
        "schemes": config.schemes,
        "semesters": config.semesters,
        "branches": [{"code": code, "name": name} for code, name in rows],
        "categories": [name for (name,) in categories],
    }
