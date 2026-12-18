# Overnight log

Where the build stands, so it can continue after a pause. Newest last.

## 18 December

- 03:45 Started. Usage: 5-hour window 0%, week 50%.
- 03:48 The session closed by accident; the design worker had made nothing yet and was started again.
- 03:55 Pull request 1: tests written (blind to workers), spec in the lead's scratch notes, Fable test review running. Design tokens (Fable) running on branch pr-5.
- 03:58 Design tokens done on pr-5 (5 min). Pull request 1 opened (#1): 47 tests pass; lead fixed the password escaping, one timeout and removed unneeded cross-origin rules (the page uses the dev server's proxy).
- 04:02 Pull request 2 (reading documents): spec and tests written, Fable test review running.
- Pull request 2 opened (#2, stacked on #1): 90 tests pass; the real timetable page 3 is read with OCR and every code lands under its semester. Pull requests 3 to 5: tests written and reviewed; pull request 3 is being built.
- Pull request 3 opened (#3, stacked on #2): 125 tests pass. Pull request 4 (asking) and pull request 5 (pages) are being built at the same time; they share no files.
- Pull request 5 opened (based on main): 20 tests pass; both pages checked by screenshot on desktop and phone. For the UI loop: the selects use the browser's plain arrow, and the chat page has a large empty gap above the samples.
- Pull request 4 (asking) opened (#5 on GitHub, stacked on #3): 177 tests pass three runs in a row; both model tests pass. Known small gap: when the admin marks a reported answer valid while memory holds other answers for the same wording, the next ask makes one extra model call.
- 09:08 Resumed after the connection drop. Pull request 6 (admin page): branch `pr-6` starts from `pr-4` with `pr-5` merged in, so its GitHub diff also shows the frontend of #4 until #4 is merged. Spec and tests written; Fable test review running.
- Pull request 6 (admin page) opened (#6, stacked on #5): 43 frontend and 177 backend tests pass; upload to approval run in a real browser against the test database. For the UI loop: the piece text box shows only two lines, the category select cuts long names, and there is no tab icon yet.
- UI loop: the rounds should have started when the landing and chat pages were done; the lead missed it and the owner asked. Round 1 started on branch `pr-8` (from `pr-6`), Fable, at most 5 changes per round; the next round starts as soon as one ends, until a round finds nothing worth changing or usage runs low. Answers in screenshots are faked, so the loop makes no Nemotron calls.
- The owner widened the UI loop: study the Nothing and Apple sites and public design markdown files, map every component of the product to them, question every text, and plan each screen by what the first viewport shows. A Fable research worker runs next to round 1 and writes the plan that later rounds build from. The no-comments rule is now "never" in the global rules too; a search found no comments in any branch.
- UI round 1 committed and opened as #7 (stacked on #6): dot arrows on dropdowns, calmer field focus, no gap at the chat start, full piece text, a tab icon. Lead's mistake: the round shared the test database with a worker running the backend tests, which reset it mid-round. From round 2 the UI loop reads the real database after the demo load, read-only. For round 2: on the phone the first message touches the profile row; the question box focus ring looks doubled.
- PR 7 (demo data and check scripts) opened as #8 on #6. Real load: the timetable's page 6 backlog column had no single semester, so approval stopped; the lead added a test and a small loader fix that fills missing labels from the document (semester all for that piece). Four search rows and one answer row pointed at text only in the replaced registration circular; the lead pointed them at the revised notice. Search: top 1 0.90, top 3 0.96; cut-off stays 0.55 (0.50 lets 4 of 10 off-topic questions through). Real model: 39 of 40, 29 calls. The miss, the ID card rule, sits in a one-piece circular and scores 0.51.
- UI research done (Fable): plan for rounds 2 to 6 in the scratchpad (ui/research/research.md). Main findings: the chat first screen splits the selects from the input; the landing hero is larger than any working Apple page; the review page shows eight red marks for two pieces and Approve sits far down; no loading or waiting states. Round 2 (chat first screen) started on the real database, read only. Short option texts ("5", "CS - ...") are pinned by many tests, so they wait for a later round and the owner's yes.
- UI round 2 pushed to #7: the empty chat is one block (heading, selects, input, chips), round send button, report flag on the source row, waiting dots, fade-in; no test changed. Round 3 (landing) started. The lead kept "Take a demo" (the owner's own words for the landing) and rejected the research's rename to "Ask a question"; cutting the duplicate nav pill needed one test edit (two demo links to one), committed by the lead as 83b00ab.
- UI round 3 pushed to #7: one demo pill, hero 84px to 64px (two lines at 1280), the sample tile whole in the first viewport at 1280x800 and built from the real answer classes, four shorter landing texts, one swipeable chip row on the phone. Round 4 (review page) started: sticky approve bar, quieter errors, "Page" on the picker, phone image cap, loading dots; pinned texts unchanged, so no test edits.
- UI round 4 pushed to #7: Approve in a bar stuck to the bottom (was 1,640px down), red marks on a two-piece page 6 to 2 (only the icon is red), "Page" on the picker, a piece badge only when it differs, phone image capped at 28svh (45% would push the text off screen; accepted), loading dots. Lead's setup gap: page images were saved in the pr-7 worktree that ran the load; pr-8's data/uploads is now a link to it. Round 5 (documents and questions) started; the lead changed two date asserts to "2 Nov 2026" (862021e).
- UI round 5 pushed to #7: admin dates as "2 Nov 2026" (no time zone shift: the string is split, never parsed), a one-row upload area (table rows in the first viewport at 1280x800: 2 to 6), loading dots on every admin page, the report count leads the answer card with one filled button, the review image capped above the bar once stuck (at scroll 0 it still runs 126px under the bar; the lead accepted that). Round 6 (finish) started: tab titles, skip link, stacked phone table, review details, styled desktop select list. Left out: route cross-fades (they would move focus on every route change).
- UI round 6 pushed to #7, with a follow-up: tab titles, skip link, stacked phone document rows (with the column word "Pieces"), the similar number on the match row (own line under 30rem), base-select list on desktop; keyboard focus ring measured on the restyled selects. All six planned rounds done. The loop pauses here: the next real gains change texts the tests pin, which needs the owner's yes.
- Gap found by the lead: docs/build-plan.md lists a Playwright browser test once per pull request, but no test file exists. The browser checks were run as one-off scripts (the PR 6 upload-and-approve run, the screenshot runs of each UI round), not as a committed test. To raise with the owner: add one committed end-to-end test (landing, chat with a faked answer, admin upload and approve on the test database).

## Choices made alone

- Separate working folders under `../faq-worktrees/` (one per branch), so parallel workers never share files.
- The answer model's backup switch sits in the answer-model part (pull request 1), not in the asking flow (pull request 4). The asking flow only counts calls.
- An answer with three reports from different students stays hidden (students get the "ask the exam section" reply, with no model call) until the admin edits it or marks it valid, as `design.md` section 16 says. Re-asking does not regenerate it.
- Timetable codes written `B**501` are expanded into one piece per branch (`BCS501` for CS), with subject names from `data/subjects.csv`, so "When is Computer Networks?" finds the right code.
- Profile choices (schemes, semesters 1 to 8) live in `backend/config.yaml`; branches live in the database with their spellings.
- No category router before the search: the search covers every category at once, so a wrong category guess can never hide the right piece. For a few hundred pieces an exact scan is fast. `router_min` and `router_margin` were not added.
- Memory of saved answers is filled on first use of each wording, not at start.
- `GET /api/options` also lists the categories, so the admin page reads them from the database instead of a second copy in the frontend.

## Skipped, for the owner

- The weekly halving of answer popularity (`hit_count`). It only matters after weeks of use.
- A separate category step before the search; the search covers all categories, which is fast for a few hundred pieces.
- Admin page: no valid-until date on pieces, no deleting of answers (hiding covers it), no login (the backend listens on this laptop only).

## Known limits

- Digital PDFs: PR #10 cuts them at heading lines. Before it, they were cut only by word count.

## Questions for the owner

1. Withdrawing a correction. When a new circular replaces an old piece for the same students and the new circular is later withdrawn, the old piece stays retired, so neither text answers. Example: the revised late fee circular is withdrawn; students then get "ask the exam section" for the late fee. Recommendation: keep it so for the demo (the admin uploads the right circular again). Yes or no?
2. Smaller pieces: each 300-word circular is one piece, so a single rule inside it can score under the cut-off (the ID card question). Recommendation: cut the text at headings and short sections in the documents step, in its own small PR with tests, after the current PRs are merged.

## Owner's answers, 18 Dec (morning)
- Withdrawing a correction: no. The owner: holding the history of every change, with caches updated, is not the right idea. Open concern from him: students who already got a wrong answer before a correction cannot be reached (no login).
- Smaller pieces: yes.
- UI: desktop and laptop only from now; phone work dropped (so the short dropdown options are dropped). Approved text changes: the profile line under a question only when it changed; a visible "Wrong answer?" by the flag; "Reported" instead of "Reported. Thank you.".
- He asked for a word-by-word audit of every text by many agents, and to keep asking how the UI can be better. Five Fable auditors started, one per screen, read only, on the demo database.
- Committed browser test: yes.
- Lead's honest answer to him: the earlier research audited every text at sentence level, one agent, not word by word.
- Text audit done: five reports in the scratchpad (ui/audit/landing.md, chat.md, documents.md, review.md, questions.md). Lead verified three claims in code and shots: the upload busy state breaks the field row; "N saved answers updated" is wrong (the count is invalidated plus blocked answers); the withdraw confirm keeps the old approve message. Lead rejected two proposals: shorter chips (they are sent to the model as they are) and the landing lead as a fragment (full sentences).

## Plan after the owner's "yes to all" (18 Dec)
Approved: the audit's text and layout changes; chat profile folds to one line with Change after the first question; source line opening the page waits; an Admin link on the landing; upload Scheme and Semester must be picked (no default All); pending documents first; a piece with a match of 90% or more must get an action picked; Restore for a withdrawn document; Done on an unanswered question; "Saved. Students see this answer now." after saving a hidden answer; smaller pieces by line-shaped headings (option A); a committed browser test; pieces work in parallel with the UI rounds.

Units, in order:
1. Pieces (backend, new branch pr-10 from pr-7, Opus, TDD): line-shaped headings in PDF text. Runs in parallel with units 2 to 4.
2. Round 7 (pr-8, frontend plus the backend fallback texts): chat and landing.
3. Round 8 (pr-8): documents and questions.
4. Round 9 (pr-8): review.
5. Restore and Done (new branch pr-11 from pr-8, Opus for the backend, TDD): needs new endpoints.
6. Browser test (lead, on pr-11).

Clash written down before starting: the UI rounds screenshot the demo database, and unit 1 ends with reloading that database. The pieces worker never reloads it; the lead reloads it between two UI rounds, when no round is shooting. Rounds 7 to 9 all touch frontend files in pr-8, so they run one after another, never together.


## 18 Dec, later
- Unit 1 done: smaller pieces, PR #10 (base pr-7). Tests reviewed (4 gaps closed), Opus built it, 216 backend tests pass. Demo database backed up to the scratchpad (demo-db-before-reload.dump), emptied and reloaded from pr-10: circulars now 5-8 pieces each. Retrieval top 1 0.84 (was 0.90), top 3 0.94 (0.96), top 10 1.00 (0.98). Real model 40 of 40 with 30 calls (was 39 of 40). The ID card question now answers. retrieve_min stays 0.55.
- The backend on port 8000 now runs from pr-10 on the demo database; UI rounds read it.
- Round 7 (chat and landing): tests written and reviewed (5 gaps closed), Fable worker started.
- The owner asked to update exam_chatbot_pipeline.html (not in git) to show the built flow, flow part only. Backup in the scratchpad; Opus worker started from a checked facts file (flow/FACTS.md).
- Flow page done: exam_chatbot_pipeline.html redrawn from the built code (35 edges, 8 modes, check script clean). Lead fixed two sub-lines (splitter at headings, labeller "marked").
- Round 7 done and pushed (pr-8 up to 3b2a711). Round 8 done and pushed (up to c5413d2): tests reviewed twice by mutants, ApiError in admin.ts, counts in the text font.
- Next, after the usage reset: round 9 (review page), unit 5 Restore and Done (pr-11), unit 6 browser test, design.md known limit (students who saw a wrong answer cannot be reached), PR #7 body update for rounds 7 and 8.
- The backend on port 8000 runs from pr-10 (smaller pieces) on the demo database; it still sends the old "Please" texts until pr-8 and pr-10 meet.

## Review fixes and the parked work, 18 Dec (afternoon)
The owner: "ok get the remaining parts done." No PR is merged.

### Review fixes
All ten PRs have the fixes of the review, each on its own branch and merged upward, with no rebase and no force push. The fixes of PR #3 (pr-3) reached GitHub later than the others: the lead had reported them as pushed while they were only on the laptop, and found it in a trial merge. Each PR description has a "Review fixes" section with its current check results.

Choices made alone:
- The review asked that a replaced text comes back when its replacement is withdrawn. Refused, because the owner decided on 18 Dec that a correction has no undo.
- A model reply that ends its last sentence with "Source: 1" is now read as a source line (PR #5). Before, such an answer showed the raw text and was not saved.
- A list item is never a heading (PR #10). Neither the review nor the tests had seen it: the first reason in a list became a heading, so the sentence before it lost its list.
- The Review page round went into the new PR and not into #7, so the second look at #7 sees only its review fixes.

### Demo database
Backed up, emptied and reloaded from pr-10, so the saved demo answers and the unanswered list are gone. A second load added nothing. Search on the 60 questions: top 1 0.86 (was 0.84), top 3 0.94 (same), top 10 1.00 (same). `retrieve_min` stays 0.55: no off-topic question gets through.

Real model on the reloaded documents: 40 of 40 right, one model call for each question. The earlier counts (29 and 30 calls) left out the questions with no answer, which also cost one call each.

### The parked work, PR #11 (pr-11, on #7)
- Review page round 9, the Restore button, the Done button, and one browser test of the whole story with fake parts.
- `docs/design.md` now names the known limit: a student who saw a wrong answer before a correction cannot be told.
- Trial merge of all eleven branches in the merge order below, in a throwaway copy: no conflict; 299 backend tests, 109 frontend tests and the browser test pass.

### Known limits found on the way
- Text is split page by page. When a section runs over a page break, its last words (fewer than 20) can land under the next page's first heading. No demo document has this.
- Phone layout: dropped for now by the owner. Check it before any phone demo.
- A wrapped PDF title can become its own heading, and a short signature line after a sentence reads as a heading (PR #10).

## Merge notes for the reviewer
- Order: #9, #1, #2, #3, #5 (pr-4), #4 (pr-5, into main), #6, #8 (pr-7), #10 (pr-10), #7 (pr-8), then the new PR (pr-11, on #7).
- #7 (pr-8) and #8 (pr-7) both sit on pr-6; #10 sits on pr-7; #11 sits on #7.
- The demo database holds the smaller pieces, loaded from pr-10. Never commit data/uploads (untracked in the worktrees).
