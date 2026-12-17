# Exam FAQ chatbot

Answers exam questions from approved documents only, and says so when they do not hold the answer. A college project, not an official exam service.

Status: design and setup are done. The app is not built yet.

- Design: `docs/design.md`
- Why each tool: `docs/stack-research.md`
- Look: open `mockup/landing.html` in a browser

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

Create the two databases named in `.env`, with the user from `.env` as owner, and run `create extension vector` in each as a superuser.

## Run the backend

```
cd backend && .venv/bin/uvicorn --factory app.main:build --host 127.0.0.1 --port 8000
```

It applies the database migrations on start. How the parts fit: `docs/backend.md`.
