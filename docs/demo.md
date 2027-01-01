# Demo data and checks

The demo uses twelve made-up circulars and pages 1 to 6 of the real timetable. Every circular is marked "Sample" and has no college name or letterhead. The real timetable PDF is never committed.

## The documents

The circulars are markdown files in `data/demo/documents/`, numbered `01` to `12` in load order. Each starts with front matter (`title`, `issued_on`, `scheme`, `semester`, `branch`, and `replaces` only in file 12), then the body. The first body line is always `Sample document, made up for a college project demo.` The reader (`backend/scripts/demo/documents.py`) refuses a file with a missing key, a bad date or a body that does not start with that line.

## Make the PDFs

The loader makes the PDFs itself. To look at one, run from `backend`:

```
.venv/bin/python -c "from pathlib import Path; from scripts.demo.documents import read_document, to_pdf; Path('01.pdf').write_bytes(to_pdf(read_document(Path('../data/demo/documents/01-exam-registration.md'))))"
```

Each PDF is A4 with a grey "Sample" line on every page. The text is real text, so the PDF reader finds it.

## Load the demo

Start the backend (the database must be migrated), then from `backend`:

```
.venv/bin/python -m scripts.demo.load
```

Both the loader and the answer check call the backend at `BACKEND_HOST` and `BACKEND_PORT` from `.env`; `--url` overrides it. Their requests wait up to 300 seconds.

The loader uses the same admin API an admin uses. It uploads each PDF with its title, date, scheme and semester, every circular with `is_sample` true and the timetable with false, so answers from a circular say "Sample" on the source line, fills every missing scheme, semester or branch of a piece with the document's own value, and approves all pieces. On the real timetable this matters for page 6: its 2021 scheme backlog column mixes first and second semester papers, so its piece gets semester `all`, which is right, because students of any later semester with a first-year backlog read it. It uploads the timetable first (pages 1 to 6 of the one PDF in `data/source`, scheme and semester `all`); with no PDF or more than one, it skips the timetable and says so. File 12 replaces file 01: a piece that matches a piece of the replaced document is approved with `replace`, all others with `add`. A document whose title is already approved or withdrawn is skipped, so the script can run twice. After a failed run, a title that is only pending is not uploaded again: the loader finds the pending document through `GET /api/admin/documents` (when several pending documents share a title, the one with the highest id), fills its missing labels, approves its pending pieces by the same rules as a fresh one, and returns its id like the others. It prints one line per document, and stops at the first reply that is not 2xx, with exit code 1. It never changes a piece's category.

## Check retrieval

```
.venv/bin/python -m scripts.eval.retrieval --file ../eval/retrieval.csv
```

For each row it embeds the question with the real embedder and runs the real search twice for the row's profile. The first run is the search of the app, by meaning and by words, with the values of `backend/config.yaml`. It gives the "found in top" lines: how often the expected phrase is found at rank 1, rank 3 and rank `top_k + word_k` (higher ranks are left out, so a sum of 3 reports 1 and 3). The second run is by meaning only and without a threshold. It gives, for each threshold from 0.40 to 0.80 the share of on-topic rows kept and the share of off-topic rows that still get through (noise). The suggested `retrieve_min` is the highest threshold that keeps at least 95% of on-topic rows. Copy it into `backend/config.yaml` by hand. No answer model is called. Run it again after any embedder change.

## Check the answers with the real model

```
.venv/bin/python -m scripts.eval.answers --file ../eval/answers.csv --limit 150
```

It asks each row through `POST /api/ask`. A row passes when its `expect` text is in the answer (case ignored), or, for `NOT_FOUND`, when the reply is a fallback of kind `not_found`, or, for `OFF_TOPIC`, a fallback of kind `off_topic`. Before each row it stops if the number of rows counted as model calls has reached `--limit`, and prints how many rows were not run. Every row counts except those with path `exact` or `clarify`, which never reach the model, and a row with no events counts too. The count can therefore only be too high, never let the script spend more than the limit. Exit code 1 means a row failed.

## The question files in `eval/`

| File | Columns | Holds |
|---|---|---|
| `retrieval.csv` | `question,scheme,semester,branch,expected` | 60 rows: 50 on-topic with a phrase (or a subject code for the timetable) the right piece must hold, 10 off-topic with `expected` empty |
| `audience.csv` | same | 10 rows: five questions from a CS 2022 semester 5 student, then the same five from an EC 2022 semester 5 student |
| `answers.csv` | `question,scheme,semester,branch,expect` | 40 rows for the real model check: a short fact the answer must hold, or `NOT_FOUND` for 10 questions the documents do not answer |
| `topics.csv` | same as `answers.csv` | 38 rows for the same check: 20 exam questions the documents do not answer (`NOT_FOUND`), 18 about something else (`OFF_TOPIC`) |
| `topics-unseen.csv` | same as `answers.csv` | 40 rows, 20 of each kind, that the prompt was never tried on. Once used to change the prompt, they are no longer unseen: write new ones |

## What happens when a document changes

```
.venv/bin/python -m scripts.eval.changes --url http://127.0.0.1:8100 --out changes.json
```

It needs an empty database of its own and stops if the server already has any document. It loads the circulars that replace nothing, asks every row of `eval/changes/questions.csv`, loads the changed circulars (the replacing demo circular and `eval/changes/documents`), and asks every row again. A saved answer (path `exact`) after the change means it was kept; any other path means it was cleared. It prints each row whose second answer is wrong or whose saved answer was wrongly kept or cleared, then a summary with the model calls of each round, and two comparisons: never clearing (old answers that are right before and wrong after, served as they are) and clearing everything (distinct questions that would need a new call). `--out FILE` also writes the summary and rows as JSON.

## Speed

Run it right after the change check, against the same server, with `DB_NAME` in the environment pointing at the server's database:

```
.venv/bin/python -m scripts.eval.speed --url http://127.0.0.1:8100 --out speed.json
```

It needs the same empty database of its own, now filled by the change check. It asks each question once and keeps those that have a saved answer. It then sends 1,000 requests for these, 20 at a time (median, 95th percentile, slowest, requests per second), 50 off-topic questions one at a time, and 50 identical new questions released together. For the last one it reads `query_log` and prints the model calls, the log rows and the number of different answers. The sizes are constants at the top of the script.
