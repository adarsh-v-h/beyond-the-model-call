# Backend base

All code is in `backend/app/`. It is sync Python.

- `settings.py`: every value from `.env`, all required.
- `config.py` and `backend/config.yaml`: the schemes and semesters the students can pick.
- `db.py`: `open_pool` opens the connection pool and registers the vector type. `migrate` applies the numbered files in `backend/migrations/` once each and records them in `schema_migrations`. Table changes are new numbered files.
- `adapters/ports.py`: the three small interfaces: `Clock`, `Embedder`, `AnswerModel`, and `ModelError`.
- Another `EMBEDDING_MODEL` needs a new migration for the vector size, a new `EMBEDDING_DIM` in `adapters/ports.py`, and its own query prefix.
- `adapters/clock.py`, `embedder.py`, `answer_model.py`: the real parts. The embedder loads its model on first use. The answer model tries the fallback model once if the main one fails before any text came out.
- `adapters/fakes.py`: the fake parts for tests. Fakes live only here.
- `parts.py`: `build_parts(settings, fake)` is the one place that picks real or fake parts.
- `main.py` and `api/`: `create_app` wires parts, pool and config into the web app. `build()` is the real start-up used by uvicorn. `run.py` starts uvicorn with the host and port from `.env`: `python -m app.run`. Routes so far: `GET /api/health` and `GET /api/options`.

## How to swap a part

1. Write a class that fits the interface in `adapters/ports.py`.
2. Put it in the matching file in `adapters/` (a fake goes in `fakes.py`).
3. Change the one line for it in `build_parts` in `parts.py`.

No caller changes, because callers only use the interface.
