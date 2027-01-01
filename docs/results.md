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
| Right piece in the first 10, which the model sees | 98% |

Run on the full demo set: twelve circulars and six pages of a real timetable.

The three search rows were measured again on 28 December 2026. On 19 December the right piece was in the first 10 for all 50 questions. Since 23 December long timetables are split into more pieces, and the right piece for "When is the supply exam?" is now at place 14.

Measured once more on 29 December, after text PDFs started to go through the same reader as scans (`design.md`, section 5): the three search rows are the same. All 13 documents were uploaded again for this, which took 2 minutes and 9 seconds. A page of a text PDF now takes 4.5 seconds at the median and up to 8 seconds, because a model reads it.

The prompt was chosen with the help of 37 of the 38 questions in `topics.csv`, so that score proves little. The 40 in `topics-unseen.csv` were written and committed afterwards, before they were asked once. The one miss then: "Which chapters are important for the DBMS paper?" was taken for a question that is not about exams. We did not change the prompt after seeing it.

The prompt was rewritten on 30 December for blank cells (below) and both sets were run again through the app, on Nemotron 3 Ultra: 40 of 40 and 39 of 40. The one miss now is "What is the phone number of the exam section?". The set expects no answer, but a page of the timetable prints the number, so the reply was right. The search rows did not change.

The same day all 100 questions were asked again with Super VL as the main model and Ultra as the backup: 40 of 40, 39 of 40 with the same miss, and 19 of 20 blank-cell questions. Super VL refused 45 of the 83 calls with error 429 ("Too Many Requests"), at about 10 questions a minute, and Ultra answered those. A refusal takes about 0.1 seconds, so the student hardly notices it. Ultra refused none, so it stays the main model.

### Questions with a code or a name, 1 January 2027

The app now also looks for the words of a question, and gives every date when a subject name stands in several lines (`stack-research.md`, section 10). Measured on the finished build:

| Check | Before | Now |
|---|---|---|
| `eval/words.csv`, 30 questions: the right piece reaches the model | 26 | 30 |
| `eval/retrieval.csv`, 50 questions: the right piece reaches the model | 49 | 49 |
| The same: right piece found first | 43 | 42 |
| `eval/answers.csv` | 40 of 40 | 39 of 40 |
| `eval/topics-unseen.csv` | 39 of 40 | 39 of 40 |
| `eval/blanks.csv`: a wrong value for a blank cell | 0 of 20 | 0 of 20 |
| `eval/same-names.csv` | not measured | 11 of 12 |
| Time of the search, 116 pieces | 0.4 ms | 7 ms |

- The new miss in `answers.csv` is "Will extra time be given if the paper is difficult?". The set expects no answer. In 3 of 6 more tries the model gave the rule for students with a scribe and added that the documents say nothing about a difficult paper. That is true, but it is not what the set asks for.
- The miss in `same-names.csv` is "wen is ston craft exm". The limit for questions about something else stops it, as before.

A harder test used the real names of 12 made-up timetables and a real one: 56 subject names, 22 of them with two or three dates. "Exact" means every date of that name and no other date.

| Question, real model | Names | Exact | A date missing | Also a date of a similar subject | No answer |
|---|---|---|---|---|---|
| Name as written, before | 28 | 15 | 11 | 2 | 2 |
| Name as written, now | 56 | 48 | 1 | 8 | 0 |
| Name with typing mistakes, before | 28 | 5 | 7 | 2 | 16 |
| Name with typing mistakes, now | 56 | 45 | 3 | 9 | 0 |

One answer can count in two columns. The weak point that is left is the fifth column: for "Applied Physics for CSE Stream" the answer also lists "Quantum Physics and Applications". The subject code stands next to each date, but some of these answers call both lines by the name that was asked. Four other wordings of the rule were tried on the same names, and none was clearly better.

## Blank cells

`eval/blanks.csv` holds 20 questions about three made-up tables of `eval/tables/`: 8 ask for a value that the table leaves blank, 12 for a value that is there. A blank must send the student to the exam section, and no value may be made up.

| 20 questions, real model | Before blanks were written | 30 December, Ultra as the main model | 30 December, Super VL as the main model |
|---|---|---|---|
| Right | 7 | 20 | 19 |
| No useful answer | 10 | 0 | 1 |
| Unclear by script, read by hand | 3, one of them a wrong time | 0 | 0 |

No value was wrong in either run, and all 8 blanks sent the student to the exam section. With Ultra, 7 got the fixed message and 1 got the known time and the added sentence. The script counted that last one as "READ", because a person must compare it with the table.

The one miss with Super VL is "What is the exam time of BXX506?". The student got "Sorry, I am not sure about this. Please ask the exam section." Asked 30 times, Super VL copied the row wrongly 4 times: it wrote "Date: not given" although the row has a date. The app does not accept a row that is not in the document, so the fixed message was not used.

A first version had also scored 20, but the students read "The date is not given." without the exam section. So now the model copies the value and the app decides (`design.md`, section 4).

How the prompt was chosen, on 32 new questions that are in no `eval/` file, each asked twice on the backup model, with the right table at a random place among ten pieces:

| Prompt | Right |
|---|---|
| The old text with the copied value | 59 of 64, 2 of the misses with a wrong date |
| Clear steps, three examples, temperature 0 | 64 of 64 |
| The same, with the table rules only when a piece has a blank | 64 of 64 |

The last one is in use. It is not slower than the old text. On 30 December, 16 questions about tables, each asked with both prompts, straight to the model:

| Middle time (slowest) | Old prompt | New prompt |
|---|---|---|
| Nemotron 3 Ultra | 0.69 s (1.06 s) | 0.68 s (0.78 s) |
| Nemotron 3.5 Super VL | 1.46 s (5.43 s) | 1.24 s (4.27 s) |

The new prompt is about 290 tokens longer.

Run the 20 questions on a test database, because it uploads its tables: `cd backend && .venv/bin/python -m scripts.eval.blanks`.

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

**Other table layouts, 29 Dec.** The count of 156 of 157 comes from one real timetable, so it says little about other layouts. `eval/tables/` holds 12 made-up tables: the date first or last, a branch by date grid, two and three header rows, cells merged down and across, blank cells, a fully blank row, a table of two rows, and tables with only row lines, only a header line or no lines. Each was read as a PDF page and as a scan of it (tilted 2 degrees, softened, with noise).

| 12 layouts, 308 cells | Right | Wrong and marked for the admin | Wrong without a mark |
|---|---|---|---|
| PDF page | 303 | 4 | 1 |
| Scan | 303 | 4 | 1 |

- All 4 marked mistakes are blank cells in the two tables without lines between the rows. The model joined each one to the date or time next to it. Nothing on such a page shows whether a gap is a blank or a merged cell, so the app marks every merged cell of a table without lines.
- The mistake without a mark is `--` read as `-`. Both mean that there is no exam.
- With lines between the rows, every blank cell stayed blank.
- A PDF page also gets its spelling corrected with the letters of the file. That changed no count here, because the reader had made no spelling mistake.

These pages are drawn by a program, so real photos can be harder. A layout file says `^` for "same cell as above" and `<` for "same cell as on the left". Run it with `cd backend && .venv/bin/python -m scripts.eval.tables` (about 45 seconds, Apple chip).

All 14 pages of the timetable, uploaded through the app, took 122 seconds, because its pages are dense. Scans are read one at a time, so a second upload waits. Other requests did not slow down: listing the documents took 2 ms at the median and 9 ms at the slowest while the long scan ran.

## Closing messages

A message that only closes the chat ("thanks", "ok bye") gets a thumbs-up instead of a reply (design section 4). High Five, the classifier behind it, must never give the thumbs-up to a message that needs a reply. So the first row below counts the mistakes that matter.

Results from `cd backend && HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.eval.closing`, on the 163 test messages of `eval/closing-test.json`, which were never used in training:

| Measure | Result |
|---|---|
| Test messages that need a reply given a thumbs-up | 0 of 93 |
| Test closings given a thumbs-up | 63 of 70 |
| Test complaints (`eval/closing-complaints.json`) given a thumbs-up | 0 of 60 |
| Hand-written examples that need a reply given a thumbs-up | 0 of 426 |
| Final test on Google's SGD chat messages: messages that need a reply given a thumbs-up | 0 of 300 |
| Final test on Google's SGD chat messages: closings given a thumbs-up | 256 of 300 |

The result depends on the training run: of five runs of the same recipe, three gave one decline of an offer a thumbs-up on the SGD final test, which labels it as needing a reply, and one of those also gave "thanks noted, results" from our own test a thumbs-up. The weights in the repository are from a run with neither. How the model works, its data, its cost, its known limits and the options that were tried and dropped are in [high-five.md](high-five.md).

## What these numbers do not show

- The set is small, and we wrote both the circulars and the questions.
- One laptop with no network between its parts is faster than a real server setup.
- The time of a new question depends on the free tier of the model service.
