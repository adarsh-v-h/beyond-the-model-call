# Results

Measured on 19 December 2026 on one laptop (Apple M5, 16 GB), with the app, PostgreSQL and the load script all on it. The answer model is Nemotron 3 Ultra over the NVIDIA API, free tier. The commands are in `demo.md`.

## When documents change

The question set is `eval/changes/questions.csv`: 60 questions, each with the right answer before and after the change. It was written and committed before the first run. The changed circulars are in `eval/changes/documents/`, plus circular 12 of the demo set.

1. Load 11 circulars and ask all 60 questions. Every answer that names a source is saved.
2. Approve five changed circulars: a new late fee, new hall entry times, a reissued revaluation circular with a new fee and time limit, a new result date, and a hall ticket date for CS only. After this, 16 of the 60 right answers are different.
3. Ask all 60 again.

| | Count |
|---|---|
| Questions whose right answer changed | 16 |
| Of those, old answer cleared | 16 |
| Of those, old answer still shown | 0 |
| Questions whose right answer stayed the same | 44 |
| Of those, saved answer kept | 31 |
| Of those, asked again | 13 |
| Model calls in the second round | 29 |
| Right answers, first round | 59 of 60 |
| Right answers, second round | 59 of 60 |

The other two rows of the README table are worked out from the same run, not from a second system. "Never clear" counts the first-round answers that were right before and are wrong after. "Clear everything" counts the questions that would each need a new call.

Twelve of the 13 answers were cleared because they came from a circular that was replaced as a whole, although their own sentence had not changed. The thirteenth is the wrong answer below; it had never been saved.

The one wrong answer, in both rounds: "In which month are supplementary exams held?" got "July" without the year and without a source. An answer with no source is shown and never saved.

An earlier run of the same test, before the thread fix below, gave 60 of 60 in both rounds, the same 16 cleared, and 28 calls in the second round. The model does not write the same words every time.

## Speed

| Request | Count | Median | 95th percentile | Slowest |
|---|---|---|---|---|
| Saved answer, 20 at a time | 1,000 | 19.6 ms | 23.5 ms | 35.4 ms |
| Off topic, one at a time | 50 | 8.7 ms | 9.4 ms | not recorded |
| New question, one model call | 90 | 1.3 s | 3.1 s | 23.4 s |

The saved answers came at 1,002 requests a second. The times for new questions are read from `query_log`, the app's own record of each question; the others are measured by the script.

## Fifty students, one new question

Fifty requests are released at the same moment with a question nobody has asked.

| | Before the fix | After |
|---|---|---|
| Model calls | 1 | 1 |
| Students who got the answer | 39 | 50 |
| Students who got an error | 11 | 0 |
| Slowest | 60.1 s | 0.8 s |

The web server has a shared pool of 40 threads. Each waiting student held one. The student whose call was running gave its thread back between two parts of the answer, and a waiting student took it, so the answer could not finish until the waiting students gave up. Each question now keeps a thread of its own (`backend.md`, "Many students at once").

## Accuracy and search

| Check | Result |
|---|---|
| `eval/answers.csv`: 30 questions with an answer, 10 without | 40 of 40 |
| Right piece found first | 86% of 50 questions |
| Right piece in the first 3 | 94% |
| Right piece in the first 10, which the model sees | 100% |

Run on the full demo set: twelve circulars and six pages of a real timetable.

## What these numbers do not show

- The set is small, and we wrote both the circulars and the questions.
- One laptop with no network between its parts is faster than a real server setup.
- The time of a new question depends on the free tier of the model service.
