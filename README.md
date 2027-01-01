# <img src="docs/images/mark.svg" alt="" width="44" align="absmiddle"> Beyond the model call

An exam assistant that answers only from documents a person has approved. It names the page each answer came from. When the documents do not hold the answer, it says so and records the question, so the college can see which document is missing.

It began as a college assignment: build a chatbot for exam questions. Our first idea was one model call with a few documents loaded. That works in a demo. Then we asked what happens when a circular changes, when a whole class asks the same thing at once, or when one branch has its own notice. Most of this repository is the answer to those questions.

![The same question from a CS student and an EC student gets two different dates, each with its source](docs/images/same-question-two-branches.png)

*The same question from two branches. CS has its own notice, so CS students get its date. Everyone else gets the general one.*

## What happens to a question

```mermaid
flowchart TD
    Q[Question] --> S([Is there a saved answer?])
    D[Document changes] -. clears its answers .-> S
    S -- no --> G([Is any approved text close enough?])
    G -- yes --> M[One model call, shared by all who ask it now]
    S -- yes --> A[Answer with its source]
    M -- found --> A
    M -- not found --> E([Is it about exams?])
    G -- no --> E
    E -- yes --> F[Ask the exam section, and record the missing document]
    E -- no --> O[This assistant only answers exam questions]
```

## The problems we ran into

**A saved answer can outlive its document.** Saving answers makes a chatbot fast, and it also makes it repeat an old fee after the fee has changed. Each saved answer is linked to the pieces of text it came from. When one of those pieces is replaced or withdrawn, only the answers linked to it are cleared.

**Asking the model for its source is not enough.** Our first prompt asked the model to end with a source line. For short answers it sometimes left the line out. Now the service forces the reply into a fixed format: is this about exams, was it found, which numbered pieces state it, and only then the answer. The only numbers it can give are those of the pieces we sent. The code turns a number into a title and a page, so the model never writes a source itself. A reply that fails the check is never shown.

**"I don't know" has two meanings.** "Will it rain today?" and "Can I write the exam in Hindi?" both have no answer in the documents. The first gets "This assistant only answers questions about college exams." The second sends the student to the exam section and is recorded with a count and a topic, so the college can see which document to upload next.

**The model is the slow part.** On a new question our own steps take about 20 ms. The model takes about two seconds, and sometimes much longer. If the main model is silent for 4 seconds, the same question goes to a second model.

**Similar questions are not the same question.** We wanted to save each answer and reuse it when another student asks the same thing in other words. The usual way is to let an embedding model score how alike two questions are, from 0 to 1, and reuse the answer above a chosen score. But "Can I go to the next year with 4 backlogs?" and the same question with 5 backlogs scored 0.981, and the answers are yes and no, because the limit is 4. Two wordings of one question usually scored about 0.869. So a limit low enough to accept most rewordings also accepts the wrong pair. We tried nine embedding models and none of them fixed it. A saved answer is now reused only for the same wording, after cleaning up spaces, capitals and short forms.

**One notice can apply to one branch.** When CS gets its own date, the general answer must stop for CS students and stay for everyone else. Every piece and every answer has a scheme, a semester and a branch, and the narrower one wins.

**A class asks at the same moment.** Identical new questions share one model call. Our first version passed its tests with two students. With 50 it failed: the waiting students held all the server's threads, the running call could not finish, and 11 of them got an error after 60 seconds. Each question now has its own thread, and a test with 60 students keeps it that way.

**"Thanks" is not a question.** A student who ends with "ok thanks" does not need a paragraph back. Such a message gets a thumbs-up on the student's own message and no reply. A small classifier we call High Five decides this from one extra embedding of the message, in about 2.5 ms and with no model call. It is five small networks that must all agree, trained ahead of time on 618 hand-written examples and on 5,978 chat messages from Google's Schema-Guided Dialogue data set that two AI readers labelled, and each network also gets 4,666 made-up rows of its own, such as a closing with a topic word added, often misspelled. The rule we held it to: a message that needs a reply must never get only a thumbs-up, so anything with a question mark, or a closing with a question added, is answered as usual. On 163 messages it had never seen, none of the 93 that needed a reply got a thumbs-up, and 63 of the 70 closing messages did. None of 60 unseen complaints such as "that didn't help" got a thumbs-up. On 600 labelled messages from Google's data that it had never seen, none of the 300 that needed a reply got a thumbs-up, and 256 of the 300 closing messages did. How it works, its data and its cost are in [docs/high-five.md](docs/high-five.md).

**Real documents are messy.** Timetables are tables, and some circulars are scans. Scans and photos are made straight. All pages are read on the laptop by PaddleOCR-VL-1.8, a small open model that keeps tables, lists and charts in their form, so each subject code stays under its semester. When a PDF has text, its own letters correct the spelling. On 27 test pages it got 548 of the 549 table cells and subject codes we checked right. On the five table pages of the real timetable, scanned straight, it gave 156 of 157 subject codes with the right date and time; RapidOCR gave 133, because it loses the date in merged cells. [docs/results.md](docs/results.md) lists its mistakes. A person checks every piece next to the page before any student can see it.

![The admin review page: the uploaded page on the left, one piece of its text on the right with its scheme, semester, branch and topic, and the existing piece it is 98% similar to](docs/images/admin-review.png)

*The review page. The admin reads each piece next to its page, sets who it is for, and chooses to add it, replace an older piece or skip it. Nothing reaches a student before "Approve".*

## Results

Measured on one laptop (Apple M5, 16 GB) with the real model. How each number was taken, and what went wrong, is in [docs/results.md](docs/results.md).

**When documents change.** We asked 60 questions, changed five circulars so that 16 of the answers became wrong, and asked again.

| | Old answers still shown | New model calls |
|---|---|---|
| Never clear saved answers | 16 | 0 |
| Clear everything | 0 | 60 |
| Clear only linked answers (this project) | **0** | **28** |

**Speed**

| Request | Time |
|---|---|
| Saved answer, 20 students at a time | 20 ms median, 24 ms at the 95th percentile, about 1,000 a second |
| Off-topic question, refused without a model call | 7 ms median |
| New question, sent to the model | 1.9 s median, 4.2 s at the 95th percentile |
| 50 students, one new question, same moment | 1 model call, 50 identical answers, all within 1.3 s |

**Accuracy.** 40 of 40 on our test questions, including 10 that the documents do not answer. In the test above, 60 of 60 were right before the change and 60 of 60 after it. On 40 questions with no answer in the documents, which we had never tried while writing the prompt, 39 got the right one of the two replies.

## Data we build on

High Five, the classifier that spots closing messages, is trained with the [Schema-Guided Dialogue data set](https://github.com/google-research-datasets/dstc8-schema-guided-dialogue) (SGD) from Google Research. It holds 22,825 conversations between a user and an assistant, with 231,642 user messages, 165,004 of them different. That makes it the largest data set we have worked with in this project. We picked messages marked only as thanks or goodbye, messages marked as thanks or goodbye together with something else, and requests. Two AI readers (Claude models) labelled each one, and only messages they agreed on are used: 5,978 for training, 596 for checking and 600 for a final test.

The weights of High Five in this repository are trained on our own examples and on those 5,978 SGD messages. The SGD messages themselves are not included here, so the weights cannot be trained again from this repository alone. How the data was labelled and what the model still gets wrong are in [docs/high-five.md](docs/high-five.md).

SGD is by Rastogi, Zang, Sunkara, Gupta and Khaitan ([Towards Scalable Multi-domain Conversational Agents: The Schema-Guided Dialogue Dataset](https://arxiv.org/abs/1909.05855), AAAI 2020) and is shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The MIT licence of this project covers our code, not that data.

## Limits

- It is a prototype. It runs on one laptop as one process, and the admin page has no login.
- The circulars are made up and marked "Sample". We wrote the test questions too, and there are only a few dozen pieces of text.
- Clearing works on links to pieces, so it clears more than it must: 12 answers that were still right were cleared as well.
- The format guarantees that an answer names a piece it was given. It does not prove that the piece says it. That is what the accuracy tests are for.
- A new wording always costs a model call.

## Built with

| Part | Tool |
|---|---|
| Server | Python 3.13, FastAPI, psycopg 3, plain SQL |
| Database and search | PostgreSQL with pgvector and pg_trgm |
| Embeddings | bge-small-en-v1.5, run on the laptop with FastEmbed |
| Answers | Two Nemotron models on the NVIDIA API, a main one and a backup |
| Page reader, for scans and PDFs with text | PaddleOCR-VL-1.8 on Apple chips, RapidOCR elsewhere |
| Pages | React, Vite, TypeScript, plain CSS |
| Tests | pytest, Vitest, Playwright |

Why each one was chosen, and what we tried first, is in [docs/stack-research.md](docs/stack-research.md).

## What gets recorded

| Table | One row for |
|---|---|
| `query_log` | Every question: the result, the number of model calls, the closest match and the time |
| `events` | Every upload, edit, approval, withdrawal and report, and every model call with its time and its error |
| `unanswered` | Every exam question that no document answers, with its topic and how often it was asked |

An admin action and its event are written together, so neither exists without the other.

## Set it up

You need:

| | Version | On macOS |
|---|---|---|
| Python | 3.13 | installed by `uv` |
| [uv](https://docs.astral.sh/uv/) | any recent | `brew install uv` |
| Node | 22.22 or later | `brew install node` |
| PostgreSQL with [pgvector](https://github.com/pgvector/pgvector) | 15 or later; version 17 must be 17.11 or newer, for a security fix in `pg_trgm` | `brew install postgresql@17 pgvector` |
| NVIDIA API key | free | [build.nvidia.com](https://build.nvidia.com) |

**1. Get the code and install both parts.**

```
git clone https://github.com/adarsh-v-h/beyond-the-model-call
cd beyond-the-model-call
cp .env.example .env
cd backend
uv venv --python 3.13 .venv
uv pip sync --require-hashes requirements.txt requirements-dev.txt
cd ../frontend
npm ci
cd ..
```

**2. Create the databases.** Open `psql postgres` as a superuser and run this with a password of your own. The second database is for the tests, which empty it on every run.

```
create role exam_faq login password 'your-password';
create database exam_faq owner exam_faq;
create database exam_faq_test owner exam_faq;
\c exam_faq
create extension vector;
\c exam_faq_test
create extension vector;
```

The search by words also needs the extension `pg_trgm`. It comes with PostgreSQL, and a migration switches it on at the first start, so there is nothing to type.

**3. Fill in `.env`.** Only two values are empty: `NVIDIA_API_KEY` and `DB_PASSWORD`.

**4. Start it**, each part in its own terminal.

```
cd backend && .venv/bin/python -m app.run
```

```
cd frontend && npm run dev
```

The first start downloads the embedding model (about 70 MB) and creates the tables. Scans and PDFs with text are read by PaddleOCR-VL on a Mac with an Apple chip. On every other machine RapidOCR reads the scans, and a PDF with text uses its plain text. RapidOCR loses tables on tilted pages and the dates in merged cells. The first document you upload downloads PaddleOCR-VL (about 1.9 GB); without a network that upload fails. To download it before, for example before a demo:

```
cd backend && .venv/bin/hf download PaddlePaddle/PP-DocLayoutV3_safetensors --revision e4f489dc536556fc1be02b973ba06756e0d4a2ac --cache-dir ../data/models && .venv/bin/hf download mlx-community/PaddleOCR-VL-1.8-bf16 --revision 219fa00947a7e8b1af42acf87fe7ad0ab0c29198 --cache-dir ../data/models
```

**5. Load the twelve sample circulars** in a third terminal.

```
cd backend && .venv/bin/python -m scripts.demo.load
```

| Page | Address |
|---|---|
| Ask a question | http://127.0.0.1:5173/demo |
| Upload and approve documents | http://127.0.0.1:5173/admin |
| Reported answers and missing documents | http://127.0.0.1:5173/admin/questions |

Try "What is the late fee for exam registration?", then ask it again. The first answer takes about two seconds and the second a few milliseconds.

## Change it

| To change | Where |
|---|---|
| Models, database, ports | `.env` |
| How close a piece must be, how many pieces the model sees, how many reports hide an answer, the words that mark a question as being about exams | `backend/config.yaml` |
| Short forms such as "reval" | `backend/glossary.json` |
| The embedding model, answer model, PDF reader, scan reader, file store or clock | One class in `backend/app/adapters/`, chosen in `backend/app/parts.py` |

```
backend/app/asking/      one question, from screening to saved answer
backend/app/documents/   reading a file, splitting it, review and approval
backend/app/adapters/    every outside service, each behind one small interface
backend/app/api/         the HTTP routes
backend/migrations/      the tables, as numbered SQL files
backend/scripts/         the demo loader and the measuring scripts
frontend/src/            the student and admin pages
eval/                    the questions and right answers behind every number above
```

## Check it

```
cd backend && .venv/bin/pytest -q
cd frontend && npx vitest run
cd frontend && npx playwright test
```

None of these calls the model. The browser test needs Google Chrome and uses the same test database as pytest, so run them one after the other. To repeat the measurements, see [docs/demo.md](docs/demo.md).

## Read more

| File | Holds |
|---|---|
| [docs/design.md](docs/design.md) | How it works, with the tables and the edge cases |
| [docs/results.md](docs/results.md) | Every number above, how it was taken and what went wrong |
| [docs/high-five.md](docs/high-five.md) | High Five, the classifier that spots closing messages |
| [docs/stack-research.md](docs/stack-research.md) | Why each tool, and what we tried first |
| [docs/backend.md](docs/backend.md), [docs/frontend.md](docs/frontend.md) | How the code is laid out |
| [docs/demo.md](docs/demo.md) | The sample circulars and the measuring scripts |

## Who made it

Adarsh V H and Abhinav K. MIT licence. This is not an official exam service.
