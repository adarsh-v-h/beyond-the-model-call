# Build plan

18 December 2026. How the app gets built overnight, in stacked pull requests. The design is in `design.md`. Nothing here starts before the owner's "go".

## How the work runs

- The lead writes the tests for each pull request first. Workers never see them: they build from the spec in their brief, then only run them.
- Before a worker is briefed against new tests, a read-only Fable session reviews those tests, and the lead fixes what it finds.
- The lead reviews each result against the diff, runs the slow checks once, then opens the pull request.
- Each pull request is based on the one before it. Nothing is merged; the owner merges in order.
- Up to 8 workers at once, never two on one file.
- Small, reversible choices are taken alone and listed in `docs/overnight-log.md`. Anything bigger is skipped, written down and left for the morning.
- Usage is checked before each new piece of work. Near a limit (5-hour or weekly), no new piece starts: the work stops at a clean point, a timer is set for just after the reset, and the work continues from `docs/overnight-log.md` when it rings. 1 to 2% is always left for the owner.

## Pull requests

| # | Pull request | Builds on | Worker model | Main tests |
|---|---|---|---|---|
| 1 | Backend base: settings, database tables, the swappable parts, health check | main | Sonnet | Tables exist; settings refuse a missing value; each part has a fake |
| 2 | Reading documents: PDF text, scans, table cells, splitting, suggested labels | 1 | Opus | Timetable pages 3 and 6 give every code under the right semester; branch words found; long pieces split under 512 tokens |
| 3 | Review and approval: replace, update, add, withdraw, overrides, blocks | 2 | Opus | Each action changes the right rows; a narrower piece blocks wider answers; withdraw lifts blocks |
| 4 | Asking: cache, search, the single Nemotron call, backup model, streaming, fallback | 3 | Opus | Each case of the call table in `design.md` makes the stated number of calls; answer and `NOT_FOUND` replies; one call for many students at once; Super VL used when Ultra fails |
| 5 | Landing and chat pages | 4's API (below) | Sonnet | Profile saved; answer streams in; source shown; send without a profile points to the empty field |
| 6 | Admin pages: upload, scanned page beside the text pieces, edit labels and text, choose add, replace, update or skip, approve, withdraw, unanswered list, reported answers (edit, mark correct, hide). Not built: deleting an answer, a notice when an edited answer's source changes, the older-document warning, the coverage view | 3's API | Sonnet | Upload to approval works end to end with the fake model |
| 7 | Demo data and checks: made-up documents, loading through the upload flow, test question sets, final real check | 4, 6 | Sonnet | All demo documents approved; scores printed; fixed call limit kept |
| 8 | Look and feel, in rounds | 5 and 6 | Fable | Each round: screenshots before and after, tests still pass, nothing outside the frontend's styles and components changes |

Pull requests 5 and 6 can be built while 3 and 4 are built, because the API below is fixed first.

## The UI loop

The owner, 18 December: people mostly judge a college project by its UI, so an agent keeps improving it, with ideas from Nothing and Apple.

1. First, while the backend is built: a Fable worker turns the look sample into design tokens and a short component guide. Pages 5 and 6 are built from them.
2. Then, once the pages exist, rounds run one after another, each on the same branch: take screenshots, pick at most 5 improvements, make them, check the tests and the screenshots again, commit.
3. The rounds stop when a round finds nothing worth changing, or at the usage limit. Ideas are taken as patterns, never as copied logos, fonts or images.

## API

| Method and path | Use |
|---|---|
| `GET /api/options` | Schemes, semesters and branches for the dropdowns |
| `POST /api/ask` | Body: question, scheme, semester, branch. Streams events: `token`, `done` (answer id, answer, sources, path) and `fallback` (kind, message, path). A failure is a `fallback` with kind `error` |
| `POST /api/answers/{id}/report` | Report a wrong answer |
| `POST /api/admin/documents` | Upload a file with title and issue date |
| `GET /api/admin/documents`, `GET /api/admin/documents/{id}` | List; one document with its pages, pieces, suggested labels and matching old pieces |
| `GET /api/admin/documents/{id}/pages/{n}` | A page image for the side-by-side view |
| `PATCH /api/admin/chunks/{id}` | Correct a pending piece's text, labels or `valid_until`. Returns the piece with its matches |
| `POST /api/admin/documents/{id}/approve` | Exactly one action for every pending piece: add, replace, update or skip |
| `POST /api/admin/documents/{id}/withdraw` | Withdraw a document |
| `POST /api/admin/documents/{id}/restore` | Put a withdrawn document back into review. Returns the number of pieces back in review |
| `GET /api/admin/unanswered`, `GET /api/admin/answers?reported=true`, `PATCH /api/admin/answers/{id}` | Gaps and reports; edit or hide an answer |
| `DELETE /api/admin/unanswered/{id}` | Remove a question from the unanswered list |

## Checks

| Check | Who | When |
|---|---|---|
| `pytest`, `ruff check`, `tsc`, `oxlint`, `vitest` | Workers and the lead | Every change |
| Browser test of landing, chat and admin (Playwright) | Lead only | Once per pull request |
| Real Nemotron check on the test sets | Lead only | Once, in pull request 7, with a fixed call limit |

## Nemotron calls during the build

- Every test uses a fake answer model.
- Real calls only in the final check: at most 150 overnight.

## Approval

The owner said go on 18 December, with the UI loop added.
