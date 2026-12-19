# Exam FAQ chatbot

A college demo: students ask exam questions and get answers from approved documents only. Read `docs/design.md` for how it works and `docs/stack-research.md` for why each tool.

## Tests are blind
- Only the lead writes or reads tests: `backend/tests/` and `frontend/tests/`. A worker never opens, lists or edits them. It builds from its brief and only runs them.
- A test that looks wrong is reported to the lead, never worked around.

## Checks
Quick checks, from the project folder:
- Lead: `cd backend && .venv/bin/pytest -q`
- Workers: `cd backend && .venv/bin/pytest -v --tb=no -rN | grep -v PASSED`. It names each failing test and the count, and shows no test code and no expected value.
- `cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .`
- `cd frontend && npx tsc --noEmit && npx oxlint src && npx vitest run`

Slow checks, lead only: the browser test (Playwright) and the real Nemotron check.

## Models and skills
| Work | Model | Skills |
|---|---|---|
| Hard backend logic: documents, approval, asking | Opus | `mattpocock-skills:tdd` |
| Routine backend, frontend pages, scripts, docs | Sonnet | `modern-web-guidance:modern-web-guidance` for any HTML, CSS or browser code |
| Look and feel, design review | Fable | `modern-web-guidance:modern-web-guidance` |
| Review of the lead's tests | Fable, read only | none |

## Code
- Python 3.13, FastAPI, psycopg 3, plain SQL. Table changes are numbered files in `backend/migrations/`.
- Every outside service or side effect sits behind one small interface in `backend/app/adapters/`: embedder, answer model, PDF reader, scan reader, file store, clock. The choice between real and fake is made in one place, `backend/app/parts.py`. Fakes live only in `backend/app/adapters/fakes.py`.
- Every new admin action writes one row through `backend/app/event_log.py`.
- Tests use the database named `DB_TEST_NAME` in `.env`, never `DB_NAME`.
- No code comments, no dead code, no explanations in code of what did not work. The why goes into `docs/`.
- Paths in code and docs are relative.
- Frontend: React, Vite, TypeScript, plain CSS. Light theme only. Colours, sizes and fonts come from the design tokens; no hard-coded colours in components. Icons from `lucide-react`, never emoji.

## Files and commits
- Change only the files your brief names.
- Commit by naming the paths in the same command: `git add <paths> && git commit -m "..."`. Never `git add -A` or `.`. Never push; the lead pushes.
- Never print or commit `.env`.
