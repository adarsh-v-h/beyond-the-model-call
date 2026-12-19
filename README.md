# Approved Answers

A chatbot that answers only from documents a person has approved. It names the page each answer came from, and it says so when the documents do not hold the answer.

It began as a college assignment: build a chatbot for exam questions. Our first idea was one model call with a few documents loaded. That works in a demo. Then we asked what happens when a circular changes, when a whole class asks the same thing at once, or when one branch has its own notice. Most of this repository is the answer to those questions.

![The same question from a CS student and an EC student gets two different dates, each with its source](docs/images/same-question-two-branches.png)

*The same question from two branches. CS has its own notice, so CS students get its date. Everyone else gets the general one.*

## What happens to a question

```mermaid
flowchart TD
    Q[Question, scheme, semester, branch] --> S{Saved answer for this student?}
    S -- yes --> A[Show it: no model call]
    S -- no --> R[Search the approved pieces this student may see]
    R --> G{Any piece close enough?}
    G -- no --> F[Ask the exam section: no model call]
    G -- yes --> W{Is the same question already running?}
    W -- yes --> J[Wait and share its answer]
    W -- no --> M[One model call with the best pieces]
    M -- answer and source --> V[Save it with links to its pieces]
    V --> A
    M -- not in the documents --> F
    D[Document replaced or withdrawn] -. clears only the answers linked to it .-> S
```

## The problems we ran into

**A saved answer can outlive its document.** Saving answers makes a chatbot fast, and it also makes it repeat an old fee after the fee has changed. Each saved answer is linked to the pieces of text it came from. When one of those pieces is replaced or withdrawn, only the answers linked to it are cleared.

**Similar questions are not the same question.** We wanted to reuse an answer when the wording was close. "2 backlogs" and "3 backlogs" scored 0.954 in similarity. Real rewordings scored 0.869 in the middle. No cut-off separates those, and nine embedding models did not fix it. So a saved answer is reused only for the same wording, after cleaning up spaces, capitals and short forms.

**One notice can apply to one branch.** When CS gets its own date, the general answer must stop for CS students and stay for everyone else. Every piece and every answer has a scheme, a semester and a branch, and the narrower one wins.

**A class asks at the same moment.** Identical new questions share one model call. Our first version passed its tests with two students. With 50 it failed: the waiting students held all the server's threads, the running call could not finish, and 11 of them got an error after 60 seconds. Each question now has its own thread, and a test with 60 students keeps it that way.

**Real documents are messy.** Timetables are tables, and some circulars are scans. The reader finds the ruled lines of a table so that each subject code stays under its semester, and reads scans with OCR. A person checks every piece next to the page before any student can see it.

## Results

Measured on one laptop (Apple M5, 16 GB) with the real model. How each number was taken, and what went wrong, is in [docs/results.md](docs/results.md).

**When documents change.** We asked 60 questions, changed five circulars so that 16 of the answers became wrong, and asked again.

| | Old answers still shown | New model calls |
|---|---|---|
| Never clear saved answers | 16 | 0 |
| Clear everything | 0 | 60 |
| Clear only linked answers (this project) | **0** | **29** |

**Speed**

| Request | Time |
|---|---|
| Saved answer, 20 students at a time | 20 ms median, 24 ms at the 95th percentile, about 1,000 a second |
| Off-topic question, refused without a model call | 9 ms median |
| New question, one model call | 1.3 s median, 3.1 s at the 95th percentile |
| 50 students, one new question, same moment | 1 model call, 50 identical answers, all within 0.8 s |

**Accuracy.** 40 of 40 on our test questions, including 10 that the documents do not answer. In the test above, 59 of 60 were right before the change and 59 of 60 after it.

## Limits

- It is a prototype. It runs on one laptop as one process, and the admin page has no login.
- The circulars are made up and marked "Sample". We wrote the test questions too, and there are only a few dozen pieces of text.
- Clearing works on links to pieces, so it clears more than it must: 12 answers that were still right were cleared as well.
- If the model answers without naming a source, the student still sees the answer, with no source line. It is never saved.
- A new wording always costs a model call.

## Run it

Needs Python 3.13, Node 22.22 or later, PostgreSQL 15 or later with [pgvector](https://github.com/pgvector/pgvector), and a free [NVIDIA API key](https://build.nvidia.com).

```
cp .env.example .env
cd backend
uv venv --python 3.13 .venv
uv pip sync --require-hashes requirements.txt requirements-dev.txt
cd ../frontend
npm ci
```

Fill in `.env`. Create the two databases it names, with its user as owner, and run `create extension vector` in each as a superuser. Then start both parts, each in its own terminal:

```
cd backend && .venv/bin/python -m app.run
cd frontend && npm run dev
```

Load the sample circulars with `cd backend && .venv/bin/python -m scripts.demo.load`, then open the address that the frontend prints.

Checks:

```
cd backend && .venv/bin/pytest -q
cd frontend && npx vitest run
cd frontend && npx playwright test
```

The browser test needs Google Chrome and uses the same test database as pytest, so run them one after the other. None of these checks calls the model.

## Read more

| File | Holds |
|---|---|
| [docs/design.md](docs/design.md) | How it works, with the edge cases |
| [docs/results.md](docs/results.md) | Every number above and how to repeat it |
| [docs/stack-research.md](docs/stack-research.md) | Why each tool, and what we tried first |
| [docs/backend.md](docs/backend.md), [docs/frontend.md](docs/frontend.md) | How the code is laid out |
| [docs/demo.md](docs/demo.md) | The sample circulars and the measuring scripts |

## Who made it

Adarsh V H and Abhinav K. MIT licence. This is not an official exam service.
