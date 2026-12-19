# Exam FAQ chatbot

Answers exam questions from approved documents only, and says so when they do not hold the answer. A college project, not an official exam service.

Status: the app is built in stacked pull requests. The landing page and the student chat page are the first part.

- Design: `docs/design.md`
- Demo data and checks: `docs/demo.md`
- Why each tool: `docs/stack-research.md`
- Frontend: `docs/frontend.md`
- Design system: `docs/design-system.md`
- Look: open `mockup/landing.html` in a browser. It is the first sketch; the built page has since become simpler.

## Setup

Needs Python 3.13, Node 22.22 or later, and PostgreSQL 15 or later with [pgvector](https://github.com/pgvector/pgvector).

```
cp .env.example .env
cd backend
uv venv --python 3.13 .venv
uv pip sync --require-hashes requirements.txt requirements-dev.txt
cd ../frontend
npm ci
```

Start the frontend with `cd frontend && npm run dev`.

The browser test needs Google Chrome and the test database. It starts its own two servers on ports 8100 and 5273, uses fake parts (no model call), and never runs at the same time as pytest. Run it without `--headed`: `cd frontend && npx playwright test`.

Create the two databases named in `.env`, with the user from `.env` as owner, and run `create extension vector` in each as a superuser.

## Run the backend

```
cd backend && .venv/bin/python -m app.run
```

Host and port come from `.env`. It applies the database migrations on start. How the parts fit: `docs/backend.md`.
