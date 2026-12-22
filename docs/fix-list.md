# Fix list for your bug report

This file goes through the 11 problems in your bug report of 20 December, plus two more that turned up while checking them. For each one it says whether the problem is real on today's code, where it is, and how to fix it. Where your proposed fix is right, it is kept. Where it misses a path or would cause a new problem, the fix here says so and changes it.

Line numbers are from commit `0905faf`, which is in `main`. They may move a little on your branch.

## How to work

- **Branch.** Work on `bug-fixes`. Its pull request is #19 into `main`. Commit and push there. Do not merge it.
- **Order.** Highest severity first. Claim 6 comes first only because claim 1 builds on its one-line change.
  1. Claim 6
  2. Claim 1
  3. N1 (in "Two more problems found while checking")
  4. Claim 4
  5. N3 (in "Two more problems found while checking")
  6. Claim 10
  7. Claim 2
  8. Claim 3
  9. Claim 5
  10. Claim 9
  11. Claims 7, 8 and 11: docs only (in "Not to build")
- **One fix, one commit.** Each commit holds one fix and its test, with a message that says what changed and why. Name the paths in the same command: `git add <paths> && git commit -m "..."`. Never `git add -A` or `git add .`.
- **A test first.** Each fix comes with a test that fails before the fix and passes after it. Tests use the database named `DB_TEST_NAME` in `.env`, never `DB_NAME`. Never print or commit `.env`.
- **No code comments,** not in code, SQL, config or scripts. The why goes into `docs/design.md` or `docs/backend.md`.
- **No dead code.** When new code replaces old code, delete the old code.
- **Event log.** Every admin action writes one row through `backend/app/event_log.py`, also when it is refused.
- **Table changes** are a new numbered file in `backend/migrations/`. The newest is `008_unanswered_vector.sql`, so the next one is `009_...`. Only claim 4 needs one.
- **Outside services** sit behind one small interface in `backend/app/adapters/ports.py`. The real or fake choice is made only in `backend/app/parts.py`, and fakes live only in `backend/app/adapters/fakes.py`. Claim 10 adds a method to the embedder interface.
- **Paths** in code and docs are relative.
- **Checks before each push**, from the project folder:
  - `cd backend && .venv/bin/pytest -q`
  - `cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .`
  - `cd frontend && npx tsc --noEmit && npx oxlint src && npx vitest run`
  - Tests marked `model` load the real embedding model and are skipped by default. Run them with `cd backend && .venv/bin/pytest -q -m model` when your fix touches one (claims 10 and N3).

## Accuracy and speed checks after each fix

The numbers below are what the project measures today. Each fix must keep them. Run the checks named for your fix before you push it, and put the numbers you got into the commit message or the pull request. If a number gets worse, stop and say so in the pull request before you go on; we then decide together. That way we know which fix moved which number.

All commands run from `backend`. The demo set must be loaded first (`docs/demo.md` has the steps).

| Check | Command | Today | Run it after |
|---|---|---|---|
| Search: right piece found first, in the first 3, in the first 10 | `.venv/bin/python -m scripts.eval.retrieval --file ../eval/retrieval.csv` | 86%, 94%, 100% of 50 questions | Claims 10 and 2, N3. For claim 10, load the demo set again first, because the pieces change. |
| Answers with the real model | `.venv/bin/python -m scripts.eval.answers --file ../eval/answers.csv --limit 150` | 40 of 40 | Claims 10, 1, 6 and 3, N1 and N3 |
| Questions the documents do not answer, and off-topic ones | the same command with `../eval/topics-unseen.csv` | 39 of 40 | Claims 3 and 10 |
| When documents change | `.venv/bin/python -m scripts.eval.changes --url http://127.0.0.1:8100 --out changes.json` (needs an empty database of its own) | 60 of 60 in both rounds | Claims 1, 6 and 2, N1 and N3 |
| Speed | `.venv/bin/python -m scripts.eval.speed --url http://127.0.0.1:8100 --out speed.json` (right after the change check) | Saved answer: 19.8 ms median, 23.9 ms at the 95th percentile. Our own steps for a new question: 18 ms median. | Claims 5, 9, 2 and 10, N3 |
| Closing messages | `HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.eval.closing` | 0 of 93 wrong thumbs-ups, 57 of 70 closings caught | Only if a fix touches `backend/app/asking/closing.py` or the cleaning step. None should. |

The answer checks call the real answer model on the free tier, so they take a few minutes and can hit the rate limit. `docs/results.md` holds the full numbers and how they were measured.

The fixes that change behaviour, and not only repair a bug, are agreed: the lower cut-off of N3, the five branch spellings removed in claim 4, the 400-token limit of claim 10, and the report rules of claim 1. They are agreed on the condition that the numbers above hold.

## Summary

| # | Title | Verdict | Severity | Your fix |
|---|---|---|---|---|
| 1 | A reported question stays "not found" forever | Real | High | Changed |
| 2 | Expired circulars are still searched | Real but small | Low | Changed |
| 3 | Off-topic questions are recorded when a profile has no documents | Real but small | Low | Changed |
| 4 | A notice in capital letters gets a wrong branch | Real | Medium | Changed |
| 5 | Two branches saving the same new question at once can crash one request | Real but small | Low | Kept |
| 6 | "Mark correct" brings back an answer without a branch block | Real | Medium | Changed |
| 7 | Hit counts are never halved each week | Do not build | Low | Changed: docs only |
| 8 | Memory drops whole wordings, not single answers | Not a bug | Low | Kept, one part dropped |
| 9 | A cleared answer can be put back into memory | Real but small | Low | Kept, one step added |
| 10 | Pieces are measured in words, not tokens | Real | Medium | Changed |
| 11 | Scanned timetables ignore the uploader's scheme and semester | Do not build | Low | Changed: docs only |
| N1 | "Mark correct" brings back an answer whose circular was replaced | Real | Medium | New |
| N3 | A branch block is missed just under the 0.75 cut-off | Real | Medium | New |

---

## Claim 6. "Mark correct" brings back an answer without a branch block

**What happens.** A shared answer "Project submission is on 30 May" is hidden after three reports. While it is hidden, a CS semester 5 notice with 6 June is approved with Add. No block is added, because the answer is hidden. The admin then clicks Mark correct, or edits the answer. CS semester 5 students now get 30 May.

**Where.**
- `backend/app/documents/approve.py`, `_check_saved_questions`, line 152: `where a.is_valid and ...`. A hidden answer is never compared with the new piece, so it gets no block and is never made invalid.
- `backend/app/api/admin.py`, `edit_answer`: Mark correct (lines 303 to 306) and Edit (lines 296 to 301) both set `is_valid = true`.
- The other block paths already ignore validity: `_replace` and `_inherit_hiding` in `approve.py`, and `Store._block_narrower` in `backend/app/asking/store.py`.

**How to see it.**
1. Approve a circular for all students that answers "What is the project submission date?". Ask it as an EC semester 5 student. It is saved as a shared answer.
2. Report that answer from three sessions: `POST /api/answers/{id}/report` with three different `session_id` values.
3. Upload a CS semester 5 notice with a different date and approve its piece with Add.
4. Click Mark correct on the admin Questions page.
5. Ask as a CS semester 5 student. You get the shared answer, with path `exact`.

**Your proposed fix.** You proposed running the narrower-piece check again when Mark correct makes an answer valid. That works for Mark correct, but it misses Edit, which also makes the answer valid. It also moves a function and adds a loop over the answer's wordings.

**The fix to build.**
1. In `_check_saved_questions`, delete `a.is_valid and ` from the query. Hidden answers then get their blocks at approval time, like valid ones, so Mark correct and Edit need no change.
2. A hidden answer for the same audience is now also counted in `invalidated`. That is wanted: claim 1 uses this set to delete its old reports.

**Tests to add.**
- Hide a shared answer, approve a narrower similar piece with Add, then mark the answer correct. A CS student does not get the shared answer (one model call, a new answer). An EC student still gets it with path `exact`.
- The same with Edit in place of Mark correct.
- Already tested: `test_a_new_narrower_piece_blocks_similar_wider_answers` in `backend/tests/test_approval.py` covers valid answers only.

**Docs to change.**
- `docs/backend.md`, "The actions", the paragraph that starts "After the actions": "the saved questions of valid answers" becomes "the saved questions of all answers, also hidden ones, so Mark correct or Edit cannot bring one back without its block".

---

## Claim 1. A reported question stays "not found" forever

**What happens.** Three students report the late-fee answer, because the fee really changed. The admin uploads the new circular and approves it with Replace. From then on, every student with that profile who asks "What is the late fee for exam registration?" gets "Sorry, I am not sure about this. Please ask the exam section." No model call is made, and nothing goes into the unanswered list. The answer also stays on the admin's "Reported answers" list. If the admin clicks Mark correct there, the old fee comes back (see N1).

**Where.**
- `backend/app/asking/ask.py`, `Asker._reported`, lines 153 to 164, called from `Asker._before_model` at line 120. It returns the not-found reply whenever an answer for this wording and student has `report_limit` reports.
- Reports are deleted only in `backend/app/api/admin.py`, `edit_answer`, lines 309 to 310 (Edit and Mark correct).
- `backend/app/documents/approve.py`, `approve` and `withdraw`, make answers invalid but leave their reports.
- `backend/app/api/answers.py`, `report`, stores a report even on an answer that is already hidden.
- `backend/app/asking/store.py`, `Store._write`, rewrite branch at lines 159 to 168, rewrites an answer but keeps its old reports.

**How to see it.**
1. Ask a question that a circular answers, then report the answer from three sessions (`POST /api/answers/{id}/report`, three different `session_id` values).
2. Upload a new circular and approve its piece with Replace on the old piece.
3. Ask the same question with the same profile. You get the not-found reply with 0 model calls, and the answer is still on the "Reported answers" list.

**Your proposed fix.** You proposed that `_reported` should count a reported answer only while all its source pieces are still approved, and that a rewrite should delete the answer's reports. The rewrite part is right and is kept. The source check misses Add: a new piece approved with Add makes the answer invalid, but its old source pieces stay approved, so the question still gets not-found forever. It also leaves the answer on the "Reported answers" list, where Mark correct brings back the old text.

**The fix to build.** Build claim 6 first. The rule is: a report is about the text a student saw, so when that text stops being shown, its reports go.
1. `backend/app/documents/approve.py`: add a small function that runs `delete from answer_reports where answer_id = any(%s)`. Call it inside the transaction with the final `invalidated` set at the end of `approve` (after the `_check_saved_questions` loop) and in `withdraw`. With claim 6 done, `invalidated` also holds hidden answers matched by an Add, so Replace, Update, Add and Withdraw are all covered. `_reported` then finds no reports, and the next student gets a new answer.
2. `backend/app/api/answers.py`, `report`: store a report only while the answer is shown. Make the insert `insert into answer_reports (answer_id, session_id) select %s, %s where exists (select 1 from answers where id = %s and is_valid) on conflict do nothing`. The 404 check, the count, the event (only for a new row) and the reply stay as they are. This stops a student who still has the old answer on screen from hiding the question again after the approval.
3. `backend/app/asking/store.py`, `Store._write`, rewrite branch: next to `delete from answer_sources`, add `delete from answer_reports where answer_id = %s`. This is your step 2.
4. `Asker._reported` does not change.
5. Known limit, not fixed here: a shared answer hidden by reports and then blocked for CS by a CS notice still gives CS students the not-found reply until the admin marks it correct or edits it. With claim 6 done, either action gives CS students a new answer at their next question. This matches the design's "hidden until an admin looks".

**Tests to add.**
- Three reports, then Replace the source piece (same audience). The next ask makes one model call and shows the new answer. The answer is no longer in `GET /api/admin/answers?reported=true`.
- Three reports, then Add a similar piece for the same audience. The next ask makes one model call.
- Three reports, then withdraw the document. The answer has 0 reports.
- After step 1 has cleared an answer, a report on it from a new session is not stored, and the reply shows 0 reports.
- Two reports, then Hide the answer (`PATCH /api/admin/answers/{id}` with `is_valid` false), then ask again. The rewritten answer has 0 reports, so one more report does not hide it.
- Already tested: `test_three_reports_hide_an_answer_until_an_admin_looks` in `backend/tests/test_ask_api.py` checks that, with no document change, three reports still give not-found and Mark correct clears them. Keep it passing.

**Docs to change.**
- `docs/design.md`, section 16, Cache table, row "Nemotron gives a wrong answer": add "Reports count only while the answer is shown. When an approval or a withdrawal makes an answer invalid, or a new question rewrites it, its reports are deleted, because they were about the old text."
- `docs/backend.md`: step 4 "Reported" of `Asker.ask`; the paragraph after "The actions" ("The call returns the ids..."); "Withdrawing"; step 7 "Save" (a rewrite deletes the reports); "Reports and the admin answer routes" (a report on a hidden answer is not counted).

---

## Claim 4. A notice in capital letters gets a wrong branch

**What happens.** A scanned general notice reads "THE LAST DATE FOR EXAM FEE IS 10 JUNE 2026". The upload suggests branch IS, not "check branch". If the reviewer misses it, a notice for everyone reaches only IS students.

**Where.**
- `backend/app/documents/pieces.py`, `suggest_branch`, lines 224 to 234. A spelling of 3 letters or fewer (`SHORT_SPELLING_LEN`) matches as an upper-case whole word; longer ones match in any case.
- The spellings are data: `backend/migrations/002_seed.sql`, the `branches` rows. Several are also ordinary words: `is`, `me`, `cv`, `mechanical` and `civil`.

**How to see it.** `suggest_branch` with the seeded spellings gives, today and under your line rule:

| Text | Today | Your line rule |
|---|---|---|
| "NOTICE\nTHE LAST DATE FOR EXAM FEE IS 10 JUNE 2026" | IS | none |
| "PLACEMENT DRIVE: BRING YOUR CV AND HALL TICKET" | CV | none |
| "THE LAST DATE FOR EXAM FEE IS 10 JUNE 2026. Pay online." (one paragraph) | IS | IS |
| "Bring your CV and hall ticket." | CV | CV |
| "Mechanical pencils and geometry boxes are allowed in the hall." | ME | ME |
| "Wear civil dress. Phones are not allowed." | CV | CV |
| "CALL ME AT THE EXAM SECTION" | ME | none |

**Your proposed fix.** You proposed that a short spelling counts only on a line that also has lower-case letters. It fixes the two all-caps lines, but not the others. A piece's lines are whole paragraphs, because `find_sections` and the scan reader join the lines of a paragraph, so one lower-case word anywhere lets "IS" count again. "Bring your CV" is normal mixed case. And the long spellings "mechanical" and "civil" misfire in any case.

**The fix to build.** Take out the spellings that are ordinary words. The cost is safe: a piece that names its branch only that way gets "check branch", and the reviewer picks.
1. New migration `backend/migrations/009_branch_spellings.sql` with three updates:
   - IS: `{ise,information science,information science and engineering}`
   - ME: `{mech,mechanical engineering}`
   - CV: `{civil engineering}`
2. `suggest_branch` does not change.
3. The demo documents name a branch only as "CS", and timetable pieces take their branch from the table, so neither is affected.

**Tests to add.**
- With the spellings read from the `branches` table of the test database, every text in the table above gives no branch. "Dept. of ISE", "Mechanical Engineering lab exams start on Monday." and "Civil Engineering students" still give IS, ME and CV. This test fails before the migration.
- Update the copy of the spellings at the top of `backend/tests/test_pieces.py` to match the new seed. `test_suggest_branch` there already covers "Dept. of CSE", two branches, and the lower-case "is".

**Docs to change.**
- `docs/design.md`, section 6, after "Branch is normally written in the document ...": "Spellings that are also ordinary words (is, me, cv, mechanical, civil) are not in the list, because a notice uses them as words ('BRING YOUR CV', 'mechanical pencils'). Such a piece gets 'check branch'."
- `docs/backend.md`, "Branch suggestion": change the example `("CSE", "IS")` to `("CSE", "EC")`, and add the same sentence.

---

## Claim 10. Pieces are measured in words, not tokens

**What happens.** `bge-small` reads at most 512 tokens and ignores the rest. A piece longer than that can never be found by its tail. On 20 December, 4 of the 56 timetable pieces of the real timetable were over 512 tokens, and "When is the Balake Kannada exam?" got the not-found reply. This was not checked again on today's code.

The real cause is mostly timetables. A timetable piece has no size limit at all: each column becomes one piece with every exam date in it. Text pieces are capped at 300 words, and on the 12 demo circulars the longest text piece is 197 tokens, so none is over the limit today. A text piece full of codes and dates can still pass 512 tokens, because a line such as "01-01-2027, Monday: 1BMATCS301 ...; 1BCS302 ...; 1BCS303 ..." takes about two tokens per word.

**Where.**
- `backend/app/documents/pieces.py`: `MAX_PIECE_WORDS` (line 13), `_pack` and `_cut` (lines 90 to 111), `split_sections` and `split_text` (lines 114 to 126) count words. `table_pieces` (lines 184 to 221) makes one piece per column and branch, with no limit.
- `backend/app/documents/scan_pieces.py`, `scan_pieces`, and `backend/app/documents/ingest.py`, `_page_pieces`, call them.
- `backend/app/adapters/ports.py`, `Embedder`, has no way to count tokens.
- `backend/app/asking/prompt.py`, `build_prompt`, sends every piece found. The design's 2,000-token prompt budget is not built; `docs/backend.md` already says so, but `docs/design.md` does not.

**How to see it.** Upload the real timetable, approve it, and ask "When is the Balake Kannada exam?" with a first-semester profile. You get the not-found reply. Or count the tokens of the stored timetable pieces with the tokenizer of `bge-small`.

**Your proposed fix.** You proposed a `count_tokens` method on the embedder, packing `split_text` by tokens, a prompt budget, and making sections 13 and 16 agree. The token counter and the token packing are right and are kept. They miss `table_pieces`, which is where the long pieces are. The prompt budget is not needed: with pieces of at most 400 tokens, the top 10 stay under 4,000 tokens, the number section 13 already gives.

**The fix to build.**
1. `backend/app/adapters/ports.py`, `Embedder`: add `def count_tokens(self, text: str) -> int: ...`.
2. `backend/app/adapters/embedder.py`, `FastEmbedEmbedder`: move the lazy model creation out of `_embed` into one small method that both use. `count_tokens` returns `TextEmbedding.token_count(text)` of fastembed. That count includes the two marks the model adds, and it stops at 512 because the tokenizer cuts there; that is enough to see that a text is too long.
3. `backend/app/adapters/fakes.py`, `FakeEmbedder.count_tokens`: the number of words, `len(text.split())`.
4. `backend/app/documents/pieces.py`:
   - Replace `MAX_PIECE_WORDS = 300` with `MAX_PIECE_TOKENS = 400`. Section 2 of the design already says pieces are 300 to 400 tokens, and 300 words of plain English is about 400 tokens, so plain pieces keep about their size.
   - `split_text(title, text, count, max_tokens=MAX_PIECE_TOKENS)` and `split_sections(title, sections, count, max_tokens=MAX_PIECE_TOKENS)`. A unit joins a piece only while `count` of the whole piece, title and heading included, stays within `max_tokens`. `_cut` cuts a paragraph at sentence ends, and a sentence that is too long at word ends, by the same test.
   - `table_pieces(..., count, max_tokens=MAX_PIECE_TOKENS)`: for each column and branch, start a piece with the same two top lines as today (title, then "B.E. ... Exam time: ..."). Add dated lines while the piece fits. When the next line does not fit, start a new piece with the same two top lines and the same labels.
5. `backend/app/documents/scan_pieces.py`, `scan_pieces`: take `count` and pass it to both `split_sections` calls and to `table_pieces`. `backend/app/documents/ingest.py`, `_page_pieces`: pass `parts.embedder.count_tokens` to `split_text` and `scan_pieces`.
6. Do not build the prompt budget (see the docs below).
7. After the change, load the demo again and run `scripts.eval.retrieval` again. `retrieve_min` was set on the old pieces; compare the numbers with `docs/demo.md`.

**Tests to add.**
- With a counter of one token per character, no piece from `split_text`, `split_sections` or `table_pieces` is over the limit, every dated line is kept once, and every timetable piece starts with the same two top lines.
- A timetable column longer than the limit gives two pieces with the same scheme, semester and branch.
- Tests to update: `backend/tests/test_pieces.py` (the new `count` parameter; `test_max_words_can_be_changed` becomes a token-limit test), `backend/tests/test_scan_pieces.py` (new parameter), and the `model` test `test_real_timetable_page_3_keeps_each_code_under_its_semester` in `backend/tests/test_documents.py`, which keeps one text per (scheme, semester, branch) and must join the texts that share a key. Any test embedder passed to `ingest` needs `count_tokens`.

**Docs to change.**
- `docs/design.md`: section 2, row "Piece": "at most 400 tokens". Section 5, step 2: "A piece holds at most 400 tokens, counted with the tokenizer of `bge-small`, title and heading included. A long timetable column becomes several pieces, each with the same top lines." Section 16, Retriever, row "Chunks exceed the 2,000 token budget": "Not built. Pieces hold at most 400 tokens, so the top 10 stay under the 4,000 of section 13 and are all sent." Section 16, Embedder, row "Fee tables and timetables lose their headings" is now true as written.
- `docs/backend.md`: "Splitting text" (the 300-word line), "Timetable pieces" (the split of a long column), and the `adapters/ports.py` line (the new method). The line "The category router, `dedupe_max` and the token budget of the design are not built" stays.

---

## Claim 2. Expired circulars are still searched

**What happens.** A piece has `valid_until` 1 December 2026, and today is 20 December. A student asks about it. The answer is built from the expired piece and saved already expired, so every repeat calls the model again and shows the same out-of-date text. The admin page has no `valid_until` field, so this happens only when `valid_until` was set through the API. The API also accepts a date in the past.

**Where.**
- `backend/app/asking/retrieve.py`, `search`, lines 22 to 35. Line 29 filters by status, model and audience, but not by `valid_until`. The override sub-query on lines 30 to 31 has the same gap: an expired narrower piece still hides the wider piece, so the narrower students get neither.
- `backend/app/asking/ask.py`, `Asker._has_documents`, lines 166 to 171.
- `backend/scripts/eval/retrieval.py` calls `search` on line 91.
- `backend/app/documents/review.py`, `edit_piece`, lines 72 to 73, and `backend/app/api/admin.py`, `PieceEdit` and the `edit_piece` route: a past `valid_until` is accepted.

**How to see it.** `PATCH /api/admin/chunks/{id}` with `{"valid_until": "2026-12-01"}` on a pending piece, approve the document, then ask a question that the piece answers, twice. Both asks make a model call and show the expired text.

**Your proposed fix.** You proposed passing `now` to `search`, skipping pieces past `valid_until`, and using the same rule in `_has_documents`. That is right and is kept. It misses the override sub-query, and a past date can still be typed in.

**The fix to build.**
1. `backend/app/asking/retrieve.py`: add a small function `live(alias)` that returns `({alias}.valid_until is null or {alias}.valid_until > %(now)s)`, in the style of `fits`. `search(conn, vector, student, model_name, k, now)` adds `live('c')` to the main filter and `live('n')` inside the override sub-query.
2. `backend/app/asking/ask.py`: `_before_model` already reads `now` on line 105. Pass it to `search` and to `_has_documents(conn, student, now)`, which adds `live('c')`.
3. `backend/scripts/eval/retrieval.py`: keep the `parts` that `build_parts` returns and pass `parts.clock.now()` to `search`.
4. A past date is refused: `backend/app/documents/review.py`, `edit_piece` gets `now`. When the end of the given day (the `END_OF_DAY_INDIA` time it already uses) is not after `now`, raise `DocumentError(Problem.INVALID, "valid_until is in the past")`. The route passes `request.app.state.parts.clock.now()`. `_logged_refusals` already turns this into a 422 and a failure event `piece.edit`.

**Tests to add.**
- With the fake clock after a piece's `valid_until`, a question that only that piece answers makes no model call and gets the not-found reply. Before that date it is answered as now.
- A CS piece hides a wider piece through `chunk_overrides`. After the CS piece expires, a CS student is answered from the wider piece.
- A profile whose only pieces have expired gets the no-documents reply.
- `PATCH /api/admin/chunks/{id}` with a date before the fake clock's day gives 422 and one failure event. Already tested: `backend/tests/test_review_api.py` sets a future date (2027-01-31); keep it passing.

**Docs to change.**
- `docs/design.md`, section 16, Retriever, row "Unapproved text is searched": add "Pieces past their `valid_until` are never searched, and an expired narrower piece no longer hides the wider one."
- `docs/backend.md`: step 5 "Search" ("the best `top_k` approved pieces the student may see, whose `valid_until` has not passed"), and "Before approval" (a `valid_until` before today is a 422).

---

## Claim 3. Off-topic questions are recorded when a profile has no documents

**What happens.** No approved piece fits scheme 2025, semester 8, CS. A student with that profile asks "Who won the cricket match yesterday?". They get "There are no documents for your semester yet", and the cricket question appears on the admin's list of missing documents.

**Where.** `backend/app/asking/ask.py`, `Asker._before_model`, lines 132 to 133: when there are no documents, every question is written to `unanswered`. The design (section 4, and section 16 "Nothing relevant exists") says only a question that names exams is recorded.

**How to see it.** Pick a profile with no approved pieces, ask the cricket question, and open the admin Questions page. It is listed.

**Your proposed fix.** You proposed the off-topic reply for a question with no exam word. That would call real exam questions off-topic: "What is the late fee?" has no exam word (`fee` is not in `exam_words`), and its student would be told "This assistant only answers questions about college exams." The no-documents reply is true for every question in that profile, so it should stay.

**The fix to build.**
1. In `_before_model`, line 132, record the question only when `self._names_exams(cleaned)` is true. The reply stays `NO_DOCUMENTS` for every question.

**Tests to add.**
- With no approved piece for the profile, "Who won the cricket match yesterday?" gets the no-documents reply and adds no row to `unanswered`.
- Already tested: `test_a_semester_with_no_documents_says_so` in `backend/tests/test_ask.py` asks "When is the first exam?" and expects one row. Keep it passing.

**Docs to change.**
- `docs/backend.md`, step 5 "Search", first case: "the no-documents message; the question goes into `unanswered` only when it holds one of the `exam_words`". `docs/design.md` already says this.

---

## Claim 5. Two branches saving the same new question at once can crash one request

**What happens.** A CS student and an EC student in semester 5 send "What is the late fee for exam registration?" at the same moment, before any answer is saved. Each makes a model call, which is right, because single flight is per profile. Both answers come from pieces for all students, so both are saved for all/all/all. Both saves see no saved wording and both insert one. The second insert breaks the unique key, the error leaves `Asker.ask`, that student's reply stream breaks, and no `query_log` row is written. The design says a failure gives the busy message.

**Where.**
- `backend/app/asking/store.py`, `Store._write`: the `existing` query on lines 139 to 144, then the insert on lines 145 to 158 and `_add_variant`.
- `backend/migrations/001_tables.sql`: `unique (scheme, semester, branch, cleaned_text)` on `question_variants`.
- Nothing catches the error in `Store.save`, `Asker._call`, `SingleFlight.run` (`backend/app/asking/flight.py`) or `Asker.ask`.

**How to see it.** It is hard to hit by hand, because the window is very short. The test below forces it.

**Your proposed fix.** You proposed a transaction-level advisory lock on the answer key, taken after the audience is known and before the `existing` query, so the second save waits, finds the first one's row and rewrites it. That is right and is kept as you wrote it.

**The fix to build.**
1. In `Store._write`, after `audience = _answer_audience(asked)` and before the `existing` query, run `select pg_advisory_xact_lock(hashtextextended(%s, 0))` with the key `scheme|semester|branch|cleaned` of the answer's audience. `_write` runs inside `with conn.transaction()` in `Store.save`, so the lock is released at the commit.

**Tests to add.**
- Two saves for two different student profiles whose answer audience is the same (all/all/all). Hold the first save open right after it inserts its wording: wrap `_add_variant` so it waits on an event after the insert. Start the second save, then release the first. Both return an answer id, and there is one `question_variants` row. Without the lock the second save fails with `UniqueViolation` every time, because its `existing` query runs while the first insert is not yet committed.
- Already tested: `test_many_students_asking_at_once_share_one_call` in `backend/tests/test_ask.py` covers one profile only.

**Docs to change.**
- `docs/design.md`, section 16, Cache table, row "The same cleaned question points to two answers": add "Two saves of the same audience and wording run one after the other: each takes a lock on that key first, so the second finds the first's answer and rewrites it."
- `docs/backend.md`, step 7 "Save": the same sentence.

---

## Claim 9. A cleared answer can be put back into memory

**What happens.** A student's question misses memory, and the server loads the answer from PostgreSQL while it is still valid. In that moment an approval commits and tells memory to forget that answer. The student's request then puts the old answer back into memory, and other students get it until it is forgotten again. The window is very short.

**Where.**
- `backend/app/asking/ask.py`, `Asker._answers`, lines 144 to 151: `load`, then `put`.
- `backend/app/asking/store.py`, `Store.save`, line 123: the same.
- `backend/app/asking/cache.py`, `AnswerCache.put` (lines 35 to 45) and `forget` (lines 47 to 55): nothing tells a put that a forget ran after its load.

**How to see it.** Not by hand. The unit test below shows it.

**Your proposed fix.** You proposed a counter that `forget` increases, and a `put_if_current` that stores only if the counter has not moved since before the load. That is right and is kept. One step is added: when the put is skipped, drop that wording from memory. Otherwise an older copy of the wording can stay in memory. Example: `Store.save` adds an EC answer to a wording whose CS answer is already in memory; an unrelated forget makes the put skip; memory keeps only the CS answer, so every EC student misses and calls the model again.

**The fix to build.**
1. `AnswerCache` keeps a counter, starting at 0. `forget` adds 1 under the lock, also when it removes nothing. `generation()` returns it under the lock.
2. Replace `put(cleaned, answers)` with `put_if_current(cleaned, answers, seen)`. Under the lock: if the counter is not `seen`, remove `cleaned` from memory and return; otherwise store and evict exactly as `put` does today.
3. `Asker._answers` and `Store.save` read `generation()` just before `load` and call `put_if_current` after it. The loaded answers are still used for the current request.
4. Delete `put`; no other code in `backend/app` calls it.

**Tests to add.**
- Read the counter, call `forget`, then `put_if_current` with the old counter: memory has nothing for that wording, also when an older copy was there before.
- With no `forget` in between, it is stored.
- Update `test_cache_groups_forget_and_evict_the_least_asked` in `backend/tests/test_cache.py`, which calls `put`.

**Docs to change.**
- `docs/backend.md`, "Memory": "Answers loaded before a forget are not kept: `forget` moves a counter, and a load that started before the move drops its wording from memory instead of storing it."
- `docs/design.md`, section 9, item 1: add "A load that started before the memory update is not kept."

---

## Two more problems found while checking

### N1. "Mark correct" brings back an answer whose circular was replaced

**What happens.** An answer is built from the late-fee circular. The admin replaces that circular, so the answer becomes invalid. Later the answer is on the "Reported answers" list (reported before the approval, or by students who still had it on screen), and the admin clicks Mark correct. The answer becomes valid again with the old fee, and every student who asks that wording gets it from memory. Claim 1 makes this rarer, because it deletes those reports at approval time, but the route itself still allows it.

**Where.** `backend/app/api/admin.py`, `edit_answer`, lines 303 to 306: `update answers set is_valid = %s` with no look at the source pieces. `backend/app/asking/cache.py`, `load`, checks only `a.is_valid`.

**How to see it.**
1. Ask a question and keep the answer id. Approve a new circular with Replace on the answer's source piece.
2. `PATCH /api/admin/answers/{id}` with `{"is_valid": true}`.
3. Ask the same question with the same profile. You get the old text, with path `exact`.

**The fix to build.**
1. In `edit_answer`, when `edit.is_valid` is true, run `update answers set is_valid = is_manual or not exists (select 1 from answer_sources s join chunks c on c.id = s.chunk_id where s.answer_id = answers.id and c.status <> 'approved') where id = %s`. Hide (`is_valid` false) stays as it is.
2. The reports are still deleted and the `answer.mark_correct` event is still written, as today. So an answer whose source is gone leaves the reported list but stays hidden, and the next student who asks gets a new answer built from the current pieces.
3. `is_manual` is kept valid, because its text was written by the admin, not taken from its pieces, and an admin-written answer is never rewritten automatically.

**Tests to add.**
- After a Replace of its source, Mark correct leaves the answer hidden with 0 reports, and the next ask makes one model call and shows the new answer.
- Mark correct on an edited (manual) answer whose source was replaced makes it valid.
- Already tested: `test_three_reports_hide_an_answer_until_an_admin_looks` in `backend/tests/test_ask_api.py` (Mark correct with live sources gives `is_valid` true). Keep it passing.

**Docs to change.**
- `docs/backend.md`, "Reports and the admin answer routes", the `PATCH /api/admin/answers/{id}` line: "`is_valid` true makes the answer valid only when all its source pieces are still approved, or when an admin wrote it. Otherwise its reports are deleted, it stays hidden, and the next student who asks gets a new answer."
- `docs/design.md`, section 16, Cache table, row "Nemotron gives a wrong answer": the same rule in one sentence.

### N3. A branch block is missed just under the 0.75 cut-off

**What happens.** On 20 December a CS notice scored 0.747 against a saved shared question, just under `similar_question_min` 0.75, so no block was added, and CS students kept getting the shared answer although a CS document existed. The design calls a missed block "the real risk" and says the cut-off is "set low by hand".

The gap is wider than one case. Measured with the real embedder on the CS practicals notice of the demo documents (its pieces built from the Markdown source, so close to, but not equal to, the stored pieces), the five CS questions of `eval/audience.csv` score 0.802, 0.760, 0.722, 0.707 and 0.667 against their best CS piece. At 0.75 only two of the five get a block. For example, "How long is the exam?" scores 0.707. If an EC student asks it first, the shared answer ("Each theory paper lasts 3 hours") is saved with no CS block, and CS students get it instead of "Each lab exam lasts 2 hours".

The cost of a lower cut-off: of the 60 questions in `eval/retrieval.csv`, 2 reach the CS notice at 0.70 (both true matches) and 11 at 0.65. Each extra block costs CS students one model call, once per wording. The same cut-off also decides which same-audience answers an Add makes invalid, so a lower value also means a few more rewrites.

**Where.** `backend/config.yaml`, line 3, `similar_question_min: 0.75`. It is used in `backend/app/asking/store.py`, `Store._block_narrower` (when an answer is saved), and in `backend/app/documents/approve.py`, `_check_saved_questions` (when a piece is approved).

**How to see it.** Approve all demo documents. Ask "How long is the exam?" as an EC semester 5 student, then as a CS semester 5 student. The CS student gets the EC answer with path `exact`.

**The fix to build.**
1. Measure on the stored pieces first: the five CS questions of `eval/audience.csv` against the approved pieces of the CS practicals notice. Use the test below, which builds the pieces the way the demo loader stores them.
2. Set `similar_question_min` to 0.02 below the lowest of the five scores, rounded down to 0.05. With today's numbers that is 0.65.
3. Leave `match_min` (reviewer matches) at 0.75. It is a separate setting.

**Tests to add.**
- A `model` test: render the CS practicals notice the way the demo loader does, read it back with `PdfiumReader`, split it with `split_text`, embed the pieces and the five CS questions of `eval/audience.csv` with the real embedder, and check that each question's best score is at least `similar_question_min` from `config.yaml`. It fails at 0.75.

**Docs to change.**
- `docs/design.md`, section 8, the paragraph that starts "An unneeded block costs one extra Nemotron call": give the new value and the five scores. Section 14, first paragraph: `similar_question_min` is now set from `eval/audience.csv` by that test, not only read by hand.
- `docs/backend.md`, first list, `config.py` line: "`similar_question_min` (0.65) and `match_min` (0.75)" in place of "both 0.75".

---

## Not to build

These need only a docs change. One commit for each.

### Claim 7. Hit counts are never halved each week

**Why not.** We decided not to build it. Memory holds up to 5,000 answers, and a college demo never fills it, so halving would change nothing anyone can see. Building it would add a table, a timer thread and an event for no gain now.

**Docs to change.** `docs/design.md`, section 7, item 4. It reads "Once a week every `hit_count` is halved, so last semester's popular questions fade." Change it to "Halving every `hit_count` once a week, so last semester's popular questions fade, is not built." No other doc mentions it.

### Claim 8. Memory drops whole wordings, not single answers

**Why not.** The code is right and the design sentence is wrong, as you said. `backend/app/asking/cache.py`, `AnswerCache.put`, removes whole wordings with the lowest total `hit_count`, never the one just added. A wording must stay whole: `pick` needs all its answers to find the narrowest one and to notice a tie. With one answer missing, memory would not reload the wording, and a student could get a wider answer that a narrower one should have beaten.

Your note that memory "can hold a little more than 5,000" is not right, so leave it out. `put` keeps removing other wordings until the total is at or under the limit. Only the newest wording could stay over it, and one wording holds at most one answer per audience, which is at most 252 answers.

**Docs to change.**
- `docs/design.md`, section 7, item 3: "When memory is full, the wordings with the lowest total `hit_count` leave memory first, each with all its answers; the wording just added stays. They stay in PostgreSQL. A wording is kept whole, because the lookup needs all its answers to find the narrowest one and to notice a tie."
- `docs/design.md`, section 16, Cache table, row "Memory grows without limit": "drop the least-asked wordings first (section 7)".
- `docs/backend.md`, "Memory", already describes the real rule.

### Claim 11. Scanned timetables ignore the uploader's scheme and semester

**Why not.** Today's behaviour is the safe one. A timetable page has several columns with different schemes and semesters, so one choice on the upload form cannot be right for every column. When a column header shows no semester, or two (a column for "VII / VIII"), `_semester` in `backend/app/documents/pieces.py` gives none. The label stays empty, and approval refuses a piece with an empty label until the reviewer fills it in. The fallback would silently give that column the uploader's single semester, and nothing would stop it. The real timetable is also uploaded with "all" and "all", where your fix would change nothing. Since your report, the call moved: it is now in `backend/app/documents/scan_pieces.py`, `scan_pieces`, line 44, no longer in `ingest.py`.

**Docs to change.** `docs/design.md`, section 6, first table, row "Scheme, semester": add "Timetable pieces take them from the column header instead. When the header shows none or two, the label stays empty, and approval waits for the reviewer." `docs/backend.md` already says "Timetable pieces get their labels from the table itself".
