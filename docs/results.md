# Results

Measured on 19 December 2026 on one laptop (Apple M5, 16 GB), with the app, PostgreSQL and the load script all on it. The answer model is Nemotron 3 Ultra over the NVIDIA API, free tier. The commands are in `demo.md`.

## When documents change

The question set is `eval/changes/questions.csv`: 60 questions, each with the right answer before and after the change. It was written and committed before the first run. The changed circulars are in `eval/changes/documents/`, plus circular 12 of the demo set.

1. Load 11 circulars and ask all 60 questions. Every answer is saved.
2. Approve five changed circulars: a new late fee, new hall entry times, a reissued revaluation circular with a new fee and time limit, a new result date, and a hall ticket date for CS only. After this, 16 of the 60 right answers are different.
3. Ask all 60 again.

| | Count |
|---|---|
| Questions whose right answer changed | 16 |
| Of those, old answer cleared | 16 |
| Of those, old answer still shown | 0 |
| Questions whose right answer stayed the same | 44 |
| Of those, saved answer kept | 32 |
| Of those, asked again | 12 |
| Model calls in the second round | 28 |
| Right answers, first round | 60 of 60 |
| Right answers, second round | 60 of 60 |

The other two rows of the README table are worked out from the same run, not from a second system. "Never clear" counts the first-round answers that were right before and are wrong after. "Clear everything" counts the questions that would each need a new call.

The 12 were cleared because they came from a circular that was replaced as a whole, although their own sentence had not changed.

We ran this test three times as the code changed. All three cleared the same 16 answers and showed no old one. One run, before the fixed reply format, had 59 of 60 in both rounds: "In which month are supplementary exams held?" got "July" without the year and without a source. The model does not write the same words every time.

## Speed

| Request | Count | Median | 95th percentile | Slowest |
|---|---|---|---|---|
| Saved answer, 20 at a time | 1,000 | 19.8 ms | 23.9 ms | 27.8 ms |
| Off topic, one at a time | 50 | 7.2 ms | 9.9 ms | not recorded |
| New question, sent to the model | 87 | 1.9 s | 4.2 s | 7.9 s |

The saved answers came at 997 requests a second. The times for new questions are read from `query_log`, the app's own record of each question; the others are measured by the script.

Of the time for a new question, our own steps take 18 ms at the median, 21 ms at the 95th percentile and 23 ms at the slowest. The rest is the model.

**The slowest question.** An earlier version waited up to 20 seconds for the main model. One question took 23.4 seconds, most likely that wait and then the second model. Now the second model takes over after 4 silent seconds. In the final runs of this page, 175 questions went to the model. The second model took over 7 times: 5 times because the main model was silent, and twice because the free tier refused the call (status 429). Every one of the 175 got a reply.

The usual new question became slower, 1.9 seconds against 1.3. Two things changed at once: the reply now has a fixed format, and the whole of it is checked before it is shown. We did not measure them apart, and the speed of the free tier also changes from hour to hour.

## Fifty students, one new question

Fifty requests are released at the same moment with a question nobody has asked.

| | Before the fix | After |
|---|---|---|
| Model calls | 1 | 1 |
| Students who got the answer | 39 | 50 |
| Students who got an error | 11 | 0 |
| Slowest | 60.1 s | 1.3 s |

The web server has a shared pool of 40 threads. Each waiting student held one. The student whose call was running gave its thread back between two parts of the answer, and a waiting student took it, so the answer could not finish until the waiting students gave up. Each question now keeps a thread of its own (`backend.md`, "Many students at once").

## Accuracy and search

| Check | Result |
|---|---|
| `eval/answers.csv`: 30 questions with an answer, 10 without | 40 of 40 |
| `eval/topics-unseen.csv`: 20 exam questions the documents do not answer, 20 about something else | 39 of 40 |
| `eval/topics.csv`: the same two kinds | 38 of 38, but see below |
| Right piece found first | 86% of 50 questions |
| Right piece in the first 3 | 94% |
| Right piece in the first 10, which the model sees | 100% |

Run on the full demo set: twelve circulars and six pages of a real timetable.

The prompt was chosen with the help of 37 of the 38 questions in `topics.csv`, so that score proves little. The 40 in `topics-unseen.csv` were written and committed afterwards, before they were asked once. The one miss: "Which chapters are important for the DBMS paper?" was taken for a question that is not about exams. So this one was not recorded as a missing document. We did not change the prompt after seeing it.

## Scans and photos

A scan or a photo is made straight and then read by PaddleOCR-VL-1.8, a small vision model that runs on the laptop. We chose it by reading the same 27 pages with five readers:
- 11 come from a real timetable: five different pages, two of them also in a tilted, a photographed and a curved version.
- 16 come from four pages we made, with lists, tables, merged cells, a chart and a map, each in the same four versions.

A script made the tilted, photographed and curved versions, so these are simulated photos, not photos from a phone.

| Read correctly, after straightening | RapidOCR | PaddleOCR-VL-1.8 |
|---|---|---|
| Timetable cells | 112 of 230 | 224 of 224 |
| Cells of other tables | 0 of 248 | 248 of 248 |
| List items, each as its own item | 17 of 48 | 48 of 48 |
| Chart values | 0 of 16 | 16 of 16 |
| Subject codes with their date, three list pages | 77 of 77 | 76 of 77 |
| Time for a page, median | 1.7 s | 4.8 s |
| Memory | not measured | 2.9 GB |

What it gets wrong:
- It read one subject code wrong, BKBKK107.
- It reads the printed 1 in front of some codes as the letter I, and joins words that stand on separate lines of one cell. Two small rules put the codes on our test pages right; without them, 41 of the 77 were right. On timetable pages of other courses, such as MBA, some codes still run together. The project covers only B.E.
- On one page it took a map for a chart and made up three values.
- It lost one sentence on one photo.
- It turns signatures into short words or formulas, and it cannot read a Kannada letterhead.

So a person still checks every piece next to the page before a student can see it.

All 14 pages of the timetable, uploaded through the app, took 122 seconds, because its pages are dense. Scans are read one at a time, so a second upload waits. Other requests did not slow down: listing the documents took 2 ms at the median and 9 ms at the slowest while the long scan ran.

## What these numbers do not show

- The set is small, and we wrote both the circulars and the questions.
- One laptop with no network between its parts is faster than a real server setup.
- The time of a new question depends on the free tier of the model service.
