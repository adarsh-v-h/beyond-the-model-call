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

The two totals for timetable cells differ (230 and 224) although both readers read the same 11 pages. The pages and the count sheets of that comparison were not kept, so the difference cannot be explained or repeated.

**Counted again on 20 Dec, both readers on the same pages.** We read the five table pages of the real timetable (pages 2 to 6, scanned straight, no tilted or photographed versions) with both readers and checked every exam entry against the page by eye. An entry is one subject code, or one group of codes in a grid cell, and it counts as right when the code, its date and its time are all right.

| Page | Entries | RapidOCR | PaddleOCR-VL-1.8 |
|---|---|---|---|
| 2, list, no merged dates | 35 | 35 | 35 |
| 3, grid | 29 | 29 | 29 |
| 4, list with merged cells | 41 | 25 | 41 |
| 5, list with merged cells | 25 | 17 | 24 |
| 6, grid | 27 | 27 | 27 |
| All | 157 | 133 | 156 |
| Time for a page | | 1.2 to 1.8 s | 7.2 to 7.8 s |

On a straight grid page both readers get every entry right. RapidOCR leaves the `--` cells empty and loses the "Date, Day" heading, which changes no entry. It fails where one date or one serial number spans several rows: the date lands in one row only, or is split into "12-02-2027" in one row and "Friday" in the next, so 24 of the 66 entries on those two pages have no date. It also read one serial number wrong and joined the heading row of page 5 into one cell. PaddleOCR-VL repeats a merged cell in every row it spans. Its one miss is the code BKBKK107/207, read as KBKKK107/207. It also wrote "Subject Title" where the page prints "Subject Tittle".

What it gets wrong:
- It read one subject code wrong, BKBKK107.
- It reads the printed 1 in front of some codes as the letter I, and joins words that stand on separate lines of one cell. Two small rules put the codes on our test pages right; without them, 41 of the 77 were right. On timetable pages of other courses, such as MBA, some codes still run together. The project covers only B.E.
- On one page it took a map for a chart and made up three values.
- It lost one sentence on one photo.
- It turns signatures into short words or formulas, and it cannot read a Kannada letterhead.

So a person still checks every piece next to the page before a student can see it.

All 14 pages of the timetable, uploaded through the app, took 122 seconds, because its pages are dense. Scans are read one at a time, so a second upload waits. Other requests did not slow down: listing the documents took 2 ms at the median and 9 ms at the slowest while the long scan ran.

## Closing messages

A message that only closes the chat ("thanks", "ok bye") gets a thumbs-up instead of a reply (design section 4). The owner's hard rule: a message that needs a reply must never get the thumbs-up. So the first column below counts the mistakes that matter.

The test set is 100 unseen messages written by a separate writer: 46 closings and 54 real messages. Two were later removed because they repeated training rows, which leaves 98 in `eval/closing-test.json`. The table is on the 100. Memory is the extra memory the classifier needs on the laptop.

| Classifier | Real messages given a thumbs-up (of 54) | Closings caught (of 46) | Average time | Worst time | Extra memory |
|---|---|---|---|---|---|
| Trained head on bge-small (chosen) | 0 | 38 | 2.7 ms | 3.6 ms | none |
| Llama 3.2 3B, 4-bit (MLX, local) | 1: "thx bro and the hall ticket?" | 45 | 461 ms | 545 ms | 2.5 GB |
| Nemotron 3.5 Super VL (remote) | 0 | 45 | 415 ms | 1,967 ms | remote |
| Nemotron 3.5 Lightning (remote) | 0 | 43 | 450 ms | 1,249 ms | remote |
| DeBERTa-v3-small, zero-shot | 1 | 17 | 13.6 ms | not recorded | 0.7 GB |
| DeBERTa-v3-base, zero-shot | 3 | 31 | 26.5 ms | not recorded | 1.6 GB |
| Qwen2.5 1.5B, 4-bit | 12 | 45 | 233 ms | not recorded | 1.4 GB |

Nemotron 3.5 Lightning refused 7 of the 100 calls for the rate limit.

**After the build**, on the 98, from `cd backend && .venv/bin/python -m scripts.eval.closing`: no real message of 53 got a thumbs-up, and 37 of 45 closings were caught. A message took 2.4 ms on average, 3.2 ms at the 95th percentile and 3.4 ms at the slowest. The first message after a start took 486 ms, because that version loaded the embedder and trained the classifier at that point.

**After the edge-case fixes of 20 Dec** (251 training rows, the wider question-mark guard, the request words, the emoji rule and the previous reply), on the same 98 unseen messages: no real message of 53 got the reaction, and 36 of 45 closings were caught. None of the 147 training rows that need a reply gets the reaction. A message took 1.9 ms on average, 3.3 ms at the 95th percentile and 3.6 ms at the slowest. The unseen messages were not changed and none was added to the training rows.

**After the fix of 21 Dec.** The PR review found that "thanks bro, results" scored 0.865 and got only a thumbs-up. 18 of 40 such "closing plus a topic" messages did. The cause: no training message had that shape. The fix is in the training data and the model, not in a word list, because the owner wants the model to cope with new wording and spelling mistakes. The list of request words is deleted.

- Training rows: the 294 hand-written examples, each five times, plus 666 script-made double closings and 2,000 script-made "closing plus an extra word" rows that need a reply. The extra words come from the sample documents, many with a typing mistake; some are random letters.
- The model: five small networks (64 hidden units each) on the message embedding. A thumbs-up needs all five to score at least `closing_min` (0.8), so one unsure network gives a text reply. They run as one array operation after one embedding.
- The weights are stored in `backend/closing_model.npz`. The server only loads them; nothing trains at a start or at the first message.

The test set `eval/closing-test.json` now has 163 messages: 70 closings and 93 that need a reply. They are the earlier 98 without "thnks" and "tq", which moved to the training examples at the owner's wish, plus 67 written on 21 Dec before the fix: 40 "closing plus a topic" messages, many misspelled, and 27 closings.

Results from `cd backend && HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.eval.closing`:

| Measure | Result |
|---|---|
| Real messages given a thumbs-up | 0 of 93 |
| Closings caught | 60 of 70 |
| Training examples that need a reply given a thumbs-up | 0 of 166 |
| First call, which loads the embedder | 47 ms |
| Per message | 3.8 ms average, 4.7 ms at the 95th percentile, 5.6 ms at the slowest |
| Training, `scripts.train.closing` | about 28 seconds |
| Model file | 0.5 MB |

One outside check that cannot be repeated from the repo: on 5,440 non-closing requests of the public CLINC150 intent set, 8 got a thumbs-up. Four of them are closings by our own examples ("sure", "okay", "great", "that's correct"). Four are wrong: "hola", "tiger" and two requests to find a hotel and a desk plan. Adding such requests to the training rows did not remove them, so they are a known limit.

Tried and rejected on 21 Dec:

- CLINC150 as training data. It is voice-assistant English, and wrong thumbs-ups came back, up to 4 of 40.
- A larger model on the old data. 28 of 40 "closing plus a topic" messages still got a thumbs-up.
- The old one-layer model with the made-up rows. It missed 45 of its own 132 example closings, and "thnks" scored 0.35.
- One network alone. "thanks noted, results" scored about 0.81 in 4 of 5 training runs. With five that must agree, it scores about 0.6.

What changed for students: "ok" and "sure" alone now get the thumbs-up, because they are closings in the examples. The old model scored "ok" 0.66, so it got a text reply.

**What it costs in the flow.** The same requests were sent to the app before and after this change, on the same machine and data.

| Request | Before | After |
|---|---|---|
| Saved answer, question with a question mark, median of 200 | 2.1 ms | 2.2 ms |
| Saved answer, same question without the question mark, median of 200 | not recorded | 5.8 ms, against 1.8 ms with the mark in the same run |
| Saved answer, 20 at a time, median of 1,000 | 20.3 ms | 20.1 ms |
| Off topic without a question mark, median of 50 | 7.8 ms | 12.2 ms |
| Closing message, median of 50 | 8.1 ms, slowest 5.4 s | 5.4 ms, slowest 5.9 ms |

A question with a question mark never reaches the classifier, so it costs nothing more. Any other message pays about 4 ms for one more embedding. Before the change, some closing messages were sent on to search and to the model, which is where the 5.4 seconds came from; now they stop at the classifier.

Before the fix of 21 Dec, in a browser with the real models, "ok thanks", "got it, bye" and "thank you so much sir" got the thumbs-up; "thanks, and what about the revaluation fee?", "thanks but that is wrong", "when is my result" and "hi" got a text reply.

Limits:

- 54 real messages with no mistake does not prove that mistakes never happen.
- Both the training set and the test set were written by AI models, not taken from real students.
- Each message is judged alone, without the earlier turns of the chat.

## What these numbers do not show

- The set is small, and we wrote both the circulars and the questions.
- One laptop with no network between its parts is faster than a real server setup.
- The time of a new question depends on the free tier of the model service.
