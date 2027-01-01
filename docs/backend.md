# Backend base

All code is in `backend/app/`. It is sync Python.

- `settings.py`: every value from `.env`, all required.
- `config.py` and `backend/config.yaml`: the schemes and semesters the students can pick, the similarity thresholds `similar_question_min` (0.65) and `match_min` (0.75), `retrieve_min` (0.55) and `answered_min` (0.72, when an approval deletes an open question that it answers), and the asking limits: `top_k` (10 pieces per search by meaning), `word_k` (at most 3 more pieces that hold words of the question), `word_match_min` (0.3, how alike two words must be to count as the same word with a typing mistake), `cache_size` (5,000 answers in memory), `report_limit` (3 reports hide an answer) and `flight_wait_seconds` (60). `exam_words` is the list of words and phrases that mark a question as one about exams. `retrieve_min` 0.55 was confirmed with `eval/retrieval.csv` (see `docs/demo.md`). `similar_question_min` is set from `eval/audience.csv` by a test with the real embedder, and `match_min` by hand. No field has a default in the code: `config.yaml` is the one source, and a missing value stops the start-up. `INDIA` (UTC+5:30) is defined here once, for the end of a valid-until day and for asking.
- `db.py`: `open_pool` opens the connection pool and registers the vector type. `migrate` applies the numbered files in `backend/migrations/` once each and records them in `schema_migrations`. Table changes are new numbered files. `011_word_search.sql` only switches on `pg_trgm`, the PostgreSQL extension that compares words.
- `adapters/ports.py`: the small interfaces: `Clock`, `Embedder`, `AnswerModel`, `PdfReader`, `ScanReader`, `FileStore`, the `Parts` bundle, the `Page`, `Block`, `Table`, `Cell`, `TextBox` and `ModelCall` shapes, `ModelError`, `UnsupportedFile` and `check_key` (the file key check used by both file stores). `Embedder` also counts tokens: `count_tokens` of the real one includes the two marks the model adds and stops at 512, where the tokenizer cuts. `parts.py` imports `Parts` from there, so `documents/` and `asking/` never import `parts.py`.
- Another `EMBEDDING_MODEL` needs a new migration for the vector size, a new `EMBEDDING_DIM` in `adapters/ports.py`, and its own query prefix.
- `adapters/clock.py`, `embedder.py`, `answer_model.py`, `pdf_reader.py`, `paddle_reader.py`, `scan_reader.py`, `file_store.py`: the real parts. The embedder and the scan readers load their models on first use. The answer model is described under "The answer model". The PDF reader is local and fast, so tests use the real one; it also takes a PNG or JPEG upload as one page.
- `adapters/paddle_reader.py` (PaddleOCR-VL) and `adapters/scan_reader.py` (RapidOCR): the two scan readers. Both return a list of `Block`. `adapters/paddle_text.py` turns the text of PaddleOCR-VL into blocks; it needs no model. See "Reading a scan".
- `event_log.py`: `write`, the only code that adds a row to `events`. See "Event log".
- `adapters/fakes.py`: the fake parts for tests. Fakes live only here.
- `parts.py`: `build_parts(settings, fake)` is the one place that picks real or fake parts. The real scan reader is `PaddleOcrReader` on a Mac with Apple silicon and `RapidOcrReader` on any other machine.
- `main.py` and `api/`: `create_app` wires parts, pool and config into the web app. `build()` is the real start-up used by uvicorn. `run.py` starts uvicorn with the host and port from `.env`: `python -m app.run`. Routes so far: `GET /api/health`, `GET /api/options` (schemes, semesters, branches and the category names), `POST /api/ask`, `POST /api/answers/{id}/report` and the admin routes in `api/admin.py`. `build()` also fills the vectors of the category sample questions once, after the migrations.

## Reading documents

The code is in `backend/app/documents/`. An admin uploads a file with `POST /api/admin/documents`; `ingest` turns it into pending pieces for the reviewer.

### The flow of `ingest`

1. The PDF reader turns the file into pages: the text, the words with their places, and a picture at 200 dpi. A file that is not a readable PDF, PNG or JPEG makes the reader raise `UnsupportedFile`, which the upload route turns into 415. Any other error passes through, and nothing is saved.
2. In one database transaction, the document row is written as pending. The branches and the subject names are read once per document and passed down.
3. A page with at least 30 characters of text is a text page. Any other page is a scan, and `straighten` makes its picture flat and level right after step 1.
4. The scan reader turns the picture of every page into blocks. On a text page, `with_letters` then corrects the blocks with the letters of the PDF, or the page falls back to its own text (see "Reading a text page"). From there on, all pages take the same path: each table gets its `grid` mark, `save_blocks` writes the blocks to the `blocks` table, and `scan_pieces` turns them into pieces. A page without pieces still keeps its blocks.
5. All pieces are embedded in one call and saved as pending chunks with their labels. The chunk of a table or chart has the id of its block in `block_id`; for any other chunk it is null. The document row keeps `is_sample` from the upload form's optional `is_sample` field (default false). All pieces except timetable pieces get scheme and semester from the upload form, a branch from word matching and a category from the closest sample question. Timetable pieces get their labels from the table itself.

6. Last, still inside the transaction, the original file, a PNG of each page and the crops of the blocks go to the file store under `documents/<id>/`. The original file is kept as it came. The PNG of a scan is the straight picture. If reading, embedding or a row fails, no file is written. If a file cannot be written, the error passes through and the rows are rolled back.

The endpoint commits; `ingest` never does, so an error leaves nothing in the database.

### Straightening a scan: `straighten.py`

`straighten` takes an RGB picture and gives one back. It tries two things, in this order.

1. Paper on a darker background is cut out and made flat.
   - The search uses a copy with a longest side of 800 pixels, grey and slightly blurred.
   - Outlines come from two pictures: the bright parts (Otsu threshold) and the edges (Canny, 20 and 60).
   - An outline counts as paper when it can be simplified to four corners (tolerance 1%, 2%, 3% or 5% of its length) and covers between 30% and 96% of the picture. The largest one wins.
   - The paper must be at least 40 grey levels brighter than the rest of the picture.
   - The new width is the longer of the top and bottom edge. The new height is the longer of the left and right edge. The page is not turned after this.
2. When no paper is found, a tilt of up to 8 degrees is turned level.
   - The search uses a copy with a longest side of 1000 pixels. Ink is what is at least 40 grey levels darker than its surroundings.
   - The ink is turned from -8 to 8 degrees in steps of 0.5, then around the best angle in steps of 0.1. The best angle is the one where the ink per row changes most sharply from row to row, because level text lines have empty rows between them.
   - The size stays, and the new corners take the colour of the edge.

A tilt under 0.3 degrees, a level page and a page without ink come back unchanged. A tilt of more than 8 degrees is not handled. The numbers were proven on 27 test pages.

### Reading a page into blocks

A reader returns blocks in reading order. A `Block` has a kind (heading, text, caption, table, chart or image) and its text. Tables and charts have a `Table`, and their text is empty. `area` is the place on the page as `(left, top, right, bottom)`, in thousandths of the page width and height. `PaddleOcrReader` gives it; `RapidOcrReader` does not. A text page that falls back to its own text has no areas either.

A `Table` has the number of header rows, rows and columns, and its cells in row order, then column order. The number of rows includes the header rows. Two more fields say how the table looks: `lined` (it has printed lines) and `grid`. A `Cell` has its row and column, both counted from 0 with the header rows included, its text, and its size in `rows` and `columns`. It also has `read`, `checked` and `unsure`. `with_letters` sets `unsure` on a text page. `ingest` sets `grid` with `with_grid` (in `blocks.py`, which uses `is_grid`) before the blocks are saved, whatever the reader gave: true for a timetable grid, false for any other table and for every chart (see "Timetable pieces"). An edit of the admin sets `read` and `checked` (see "Editing a table").

- A merged cell is stored once, at its top left place, with its size.
- A blank cell is stored with an empty text, so a blank on the page stays a blank.
- A merge that does not fill a rectangle cannot be drawn as one cell. It becomes single cells that all have the text and `unsure` set.
- `Table.filled` gives the full rows, with the text of a merged cell in every place it covers. The pieces are made from these rows, because each row must make sense alone. No other code copies the text of a merged cell.

`PaddleOcrReader` works in three steps:

1. The layout model PP-DocLayoutV3 finds the regions of the page, with a label, a box and a score. `keep_regions` drops a region that lies more than 80% inside another one, so nothing is read twice. A region labelled `image` never hides what lies inside it, because a picture gives no text; it is dropped only when another region covers it. When two regions cover the same place, the one with the higher score stays; with equal scores both stay.
2. PaddleOCR-VL-1.8 reads each region from a crop with 8 pixels more on each side. Tables, charts and other text have their own prompt. Regions with the label `image` are not read.
3. `to_block` turns the label and the text into a block. Page numbers and empty text are left out. `read_table` reads the table marks of the model. A table text without marks stays a text block. `area` is the box of the region, rounded.

The marks that `read_table` knows:

- `fcel` starts a cell and `ecel` is a blank cell.
- `lcel` joins the cell on its left, `ucel` the cell above, and `xcel` both. When the two belong to different cells, `xcel` joins the one above. A blank cell can be joined too.
- A join with nothing to join is a blank cell: `lcel` in the first column, and `ucel` or `xcel` in the first row or below a row that is too short.
- Short rows are filled up with blank cells.
- The header is the first row and the rows right below it that start with `ucel`.

A chart has one header row and no merged cells.

`has_lines` in `tables.py` sets `lined`. It counts the horizontal lines that cover at least 50% of the width of the crop of the table. Lines that touch or nearly touch count once. The table is lined when there are more than 3 lines, or at least one more than its rows. On real crops, tables without printed lines had 0 such lines and tables with them had 5 to 14. The second rule is for small tables: two rows have only three lines. `has_lines` does not use `find_grid`, because a table without vertical lines has no grid.

Both models come from Hugging Face, pinned by revision, and are kept in `data/models`. The first page that is read loads them, and downloads them when they are missing. The `mlx` libraries are imported only then, because other machines do not have them. `mlx` is declared directly in `requirements.in` because the reader imports it. `mlx-vlm` pulls in `opencv-python` on Apple silicon, and `opencv-python-headless` is pinned too; both install the `cv2` folder, so their two pins must stay at the same version.

All loading and reading runs in one thread that belongs to the reader. MLX works only in the thread that loaded the model, and FastAPI serves requests from many threads. So pages are read one at a time, and a second upload waits. This is true for text PDFs too. An error in that thread reaches the caller.

`fix_codes` repairs two mistakes in subject codes. It runs on all text that PaddleOCR-VL reads.

- A capital I right before a code that starts with B becomes 1: `IBPLC105B` gives `1BPLC105B`. Some codes start with 1, and the model can read that 1 as I.
- Two codes joined by an I are separated: `1BPLC105B/205BIBPLC105E/205E` gives `1BPLC105B/205B 1BPLC105E/205E`. A cell with several lines loses its line breaks, so two codes can run together, with the 1 of the second one read as I. This is done only in a run that starts with `1B`. Codes of the 2022 scheme can end with I, so `BETCK105IBETCK105J` stays as it is.

`RapidOcrReader` finds words and their boxes. `to_blocks` makes blocks from them. A page with a ruled table gives one table block with one header row. On any other page the words are joined in reading order, and `text_blocks` in `pieces.py` makes the blocks: each heading gives a heading block and each paragraph a text block. A text page that falls back to its own text uses the same function. A page without words gives no block.

### Reading a text page: `letters.py`

A text page is read from its picture, like a scan. The plain text of a PDF does not show which value belongs to which row, or which cell is blank, and answers then gave wrong dates and fees. The reader keeps the rows and the blank cells, but it can misspell a word. The letters in the PDF are exact, so `with_letters` corrects the reader with them. It never changes the kind, the area or the order of a block, or the shape of a table.

**The words of a page.** `Page.words` holds each word of the PDF text with its box, in the order of the text. A word is a run of characters without white space.

- The box is the tight box around the characters, in pixels of `Page.image`, so `y0` is the top. pdfium itself converts the page points to pixels, so turned pages are right too.
- pdfium gives a hyphen at the end of a line as U+0002, with no white space after it. It becomes `-` and ends its word. Without this, the two halves would be one word with one box over two lines.
- Other characters that cannot be printed are skipped.
- A word whose centre lies outside the picture is left out, because nobody can see it.
- An uploaded picture has no words.

**The block of a word.** A word belongs to the block whose area holds the centre of the word. When several blocks hold it, the smallest one gets it; of equal ones, the first. An image holds no words, because the text of an image is not kept in its block. A block without any word stays as the reader gave it, for example a stamp that is a picture.

**The matching steps.** A token is a run of characters without white space in the text of the reader. The tokens of a block are matched to its words; all cells of a table or chart are matched together. The letters of a text are its letters and digits, in lower case. A word is used once. Each step runs over all tokens that are still open before the next step starts, so a sure match always comes before a guess.

1. The token equals a word. It stays.
2. The token has the same letters as a word. It becomes the word, because only signs or capitals differ: `9:30` becomes `9.30`.
3. Words that are broken or run together. A run of open words that stand one after the other has, joined, the same letters as one open token, or a run of open tokens has the same letters as one open word. The joined letters must be at least 4, because shorter ones would fit by chance. The tokens stay, and all words and tokens of the run are used up. In a table or chart, a run of tokens must lie inside one cell, because a value that the reader divided over two cells is wrong in both. A token that is only a part of a word does not match: `2027` in place of `12-01-2027` is a loss, and it must get a mark.
4. The token is at least 0.8 like a word (`difflib`). It becomes the closest word, because the reader misread a letter: `KBKKK107/207` becomes `BKBKK107/207`. A token that equals any word of the block skips this step, also when that word is already used. When the reader copies one date into two rows and drops another date, the copy must not turn into the dropped date. It stays and is unmatched. The match is doubtful when the digits of the token, in order, are not all found in the digits of the word. The reader then saw another digit, and two dates on one page are so alike that the closest one can be the wrong one: `18-12-2025` for `17-12-2025` is doubtful. A lost digit, as in `12-01-202` for `12-01-2027`, or a letter in place of a digit is not. The match is also doubtful when more than one different open word is at least 0.8 like the token: `1-12-2025` can be `11-12-2025` or `21-12-2025`. This looks at all words that were open when the step began, so two rows that both lost a digit are both marked.
5. Any other token stays and is unmatched. A token without letters or digits, such as `•`, is never unmatched.

White space between the tokens stays as the reader gave it.

**Headings, texts and captions.** After the matching, the letters of the block are compared with the letters of its words, in any order. When they are the same, no token is unmatched and no match was doubtful, the corrected text is kept, with its line breaks. The letters alone are not enough: `21 January` has the same letters as `12 January`. Else the reader added, dropped or misread something, so the words of the PDF, joined with spaces, replace the text. A list mark (`•`, `-`, `–` or `*`) at the start of the reader's text stays in front when the words have none, because a list mark can be a drawing and not a letter.

**Tables and charts.** A cell with an unmatched token gets `unsure`, because that text is not in the PDF at that place. A cell with a doubtful match gets the word of the PDF and `unsure`, because the word can belong to another row. A cell that was unsure stays unsure. Numbers that the reader estimates from the bars of a chart are therefore unsure when they are not printed.

**Words left over.** No word may get lost. Two kinds are left over: words that no block holds, and words of a table or chart that no step used. Words without letters or digits do not count. All words left over become one text block at the end of the page, in the order of the PDF text, with the box around them as its area. A number alone that no block holds is a page number and is dropped.

**The fallback.** The page uses its own text when the reader gives no blocks, or a block without an area, as RapidOCR does. Without areas nobody knows which word belongs to which block. `text_blocks` makes heading and text blocks from the text, so the tables of such a page lose their rows, and its blocks have no area.

**Known limits.** Two values that the reader swaps between rows are not noticed, because all cells of a table are matched together and both values are words of the PDF. A scanned PDF with a hidden text layer counts as a text page. Its picture is not straightened, and its hidden text corrects the reader, although that text comes from another reader and can be wrong.

### Keeping the blocks: `blocks.py`

Every block of a page is one row in `blocks`, so the page can be shown again as it was read. `position` is its place in the reading order and starts at 1 on each page.

- `to_json` turns a `Table` into the JSON kept in `content`, and `from_json` gives the same `Table` back. A block without a table has no `content`.
- `title` is set for tables, charts and images. The rule is `block_title`, below.
- `crop` cuts a block out of the page picture as a PNG, with 8 pixels more on each side, never past the edge of the page. Tables, charts and images with an `area` get one. It is cut from the picture that is saved as the page.
- `crop_key` makes the file key of the crop, `documents/<id>/page-<n>-block-<position>.png`. The row keeps it in `image_key`, and `ingest` saves the file under it. It is null when there is no crop, as for every block without an area.
- `to_check` is the number of cells that need a look. It is counted when the block is saved and after every edit. A block that was saved before this count existed keeps 0 until its first edit.
- `document_blocks` and `read_block` give the blocks in the shape that the admin page gets, and `load_image` gives the crop.

### Cells that need a look: `checks.py`

`reason` tells why the admin should look at a cell. It never blocks an approval. The first rule that fits wins:

1. A cell in a header row, or a cell that the admin has checked, needs no look.
2. `unsure`: the reader or `with_letters` was not sure of the text.
3. `empty`: the cell is blank. In a timetable grid this counts only in the first column, because the other blanks there mean "no exam".
4. `joined`: the cell covers more than one place and the table has no printed lines. Without lines the reader can only guess which cells belong together.

`to_check` counts the cells with a reason. `scripts/eval/tables.py` uses `reason` too, so the table score measures the marks that the admin really gets.

### From blocks to pieces: `scan_pieces`

- A heading block starts a new section, whatever its shape. Text and captions are paragraphs of the section.
- A caption also starts a section when all of these hold: it has the heading shape (see "Splitting text"), the block right after it is a text block, and the block right before it is not a table, chart or image. The layout model labels some headings as captions, and a caption that belongs to a table or picture is next to it.
- Lines inside one block are joined with a space. `split_sections` cuts the sections into pieces.
- Each table and each chart gives pieces of its own, never mixed with text (`table_drafts`). `PieceDraft.block` holds the position of the block, so the chunk can point to it. `table_drafts` needs only the one table, not the other blocks of the page.
- A table goes to `table_pieces` only when it is a timetable grid (`is_grid`). Any other table, and a grid that gives no piece, becomes sentences, one for each data row: `Day: Mon; Fee: 5.` (`row_sentences`). The names come from the header rows. A chart always becomes row sentences.
- `row_sentences` writes every column that has a name. Line breaks inside a cell become spaces, so each row stays on one line. A blank cell, also one with only white space, is written as "not given" (`BLANK`): `Date: not given; Subject code: BCS503; Fee: 500.` So the model sees that the value is missing and does not take one from another row. A row with only blank cells gives no sentence. A blank in a column without a name is left out, so a table without a header shows no blanks.
- `has_blank` tells whether a piece holds such a blank: "not given" as the whole value of a column. Normal text such as "Hall tickets are not given on Sunday." does not count.
- `block_title` gives the title of a table, chart or image: the caption right after it, else the caption right before it, else the heading of the section, else none. The title is the heading line of pieces made of row sentences. Timetable pieces have their own top lines. The caption also stays in the section text.
- An image gives no piece. Its block and its crop are kept.
- Text pieces come first, then the pieces of the tables in page order, then the pieces of the charts in page order.

### The table method

Only RapidOCR uses this method, in `scan_reader.py`. PaddleOCR-VL reads tables itself; it shares only the search for horizontal lines, through `has_lines`.

`find_grid` looks for printed table lines in the page picture with OpenCV. It turns the picture black and white, keeps only long vertical strokes (at least 1/25 of the page height, `VERTICAL_STROKE_DIVISOR`) and long horizontal strokes (at least 1/20 of the width), and counts a position as a line when the strokes there cover more than 35% of the height (vertical) or at least 50% of the width (horizontal). A ruled table has at least 3 rows and 2 columns. Lines closer than 12 pixels are merged. For each row it checks every inner vertical line; where the line is missing, the two cells are joined, as in a merged header such as "B.E. (2022 Scheme)" over four columns.

`place` puts each word box in the cell that holds its centre. A run of joined cells is one `Cell` with its number of columns. `Table.filled` repeats its text, so the scheme header reaches every column under it.

### Splitting text: `find_sections` and `split_sections`

`find_sections` finds the headings and paragraphs in plain text. `text_blocks` makes blocks from them, for a page read by RapidOCR without a table and for a text page that falls back to its own text. On any other page the blocks already say what is a heading. `split_sections` cuts the sections of every page into pieces.

- Lines are trimmed and blank lines end a paragraph.
- A line has the heading shape when it has at most 8 words (`HEADING_MAX_WORDS`), does not start with a lower-case letter or a list mark (`BULLETS`), and does not end with `.`, `?`, `!`, `:`, `,` or `;` (`HEADING_BAD_ENDINGS`). It may start with a digit.
- A line alone between blank lines is a heading when it has that shape.
- Inside a paragraph, a line is a heading when it has that shape and all of these hold: more lines follow it in the paragraph; the next line does not start with a lower-case letter; and it is the first line of the paragraph, or the line before it ends with `.`, `?` or `!` (`SENTENCE_ENDINGS`).
- A heading starts a new piece and is repeated at the top of each of its pieces.
- `split_sections` runs once for the text of each page, so the next rule is about one page. Text before the page's first heading is counted as a whole. With fewer than 20 words (`MIN_LEADING_WORDS`), it moves to the front of the first heading's text, and each of its paragraphs stays a paragraph, in the same order. With 20 words or more, or with no heading on the page, it stays in pieces of its own.
- Paragraphs are packed into pieces of at most 400 tokens (`MAX_PIECE_TOKENS`), title and heading included, counted with `count_tokens` of the embedder. `bge-small` reads at most 512 tokens, so the end of a longer piece could never be found. A longer paragraph is cut at sentence ends, and a very long sentence at word ends, by the same test.
- Each piece starts with the document title and the current heading, then a blank line, then the text.

### Timetable pieces: `table_pieces`

- `is_grid` decides whether a table is a timetable grid. Two things must hold: some row has a date in its first column, and the header of a later column names a scheme or exactly one semester. The header is the rows above the time row; the time row itself does not count. A header cell with the same text as the first cell of its row is skipped, because it is a title over the whole table. Without this rule, a plain list with the date in its first column was taken for a grid, and its subject names and fees were lost.
- `table_pieces` reads its own header without that skip, because a title over the whole table can name the scheme of a real grid.
- The exam rows start at the first row with a date (`02-01-2027`) in its first cell. While the row above holds a subject code in a later column, that row is an exam row too. Without this, a grid whose first date is blank or written as `12 Jan 2027` lost that row, and its codes were shown as the exam time. Here a subject code is a capital letter, then one or more capital letters or `*`, then at least three digits: `BXX501`, `1BXPA103` or `B**302`, but not `2022 Scheme`. `is_grid` and `table_pieces` share this rule.
- The row just above the first exam row holds the exam times; the rows above that describe each column.
- A column's scheme is the first scheme from `config.yaml` that appears as a whole word in its header. Its semester is the one Roman numeral (I to VIII) in its header; none or several gives no semester.
- Each cell is split on `/` into subject codes; spaces and a lone `*` are removed. A code needs a letter (or `**`) and at least two digits; dashes and stray marks are dropped.
- The first cell of an exam row is written as it is (`12 Jan 2027: BXX501`).
- When a row with an exam in this column has a blank date, every line of the column names its values: `Date: not given; Time: 9.30 am to 12.30 pm; Exam: BCS503`. So a code without a date is still found, and the model sees which value is missing. The time is the one from the top lines; a blank time is written as "not given" too. More than one exam in a cell is joined with `, `. White space and line breaks become single spaces, so each row stays on one line. A column without a blank date keeps the short lines.
- A blank cell under a semester is left out, because there a blank means "no exam".
- Codes such as `B**502` hold the branch as `**`. Such a column gives one piece per branch, with `**` replaced by the branch code (`BCS502`). Other columns, whose codes hold no `**`, give one piece labelled for all branches (`ALL` in `app/audience.py`).
- Each piece lists the scheme, semester, branch and exam time, then one line per exam date with the codes and subject names from `data/subjects.csv`, looked up by the column's scheme and the code. A column with no scheme gets no names. When the next line would take the piece over 400 tokens, a new piece starts with the same two top lines and the same labels.

### Branch suggestion: `suggest_branch`

Each branch has spellings in the `branches` table. A spelling of 3 letters or fewer must appear as a whole word in capitals ("CSE", "EC"). Spellings that are also ordinary words (is, me, cv, mechanical, civil) are not in the list, because a notice uses them as words ("BRING YOUR CV", "mechanical pencils"). Such a piece gets "check branch". Longer spellings match as whole words in any case. If exactly one branch is found, it is suggested; if none or several, the reviewer must choose. It never suggests `all`.

### Category suggestion

Migration 003 holds the sample questions of each category. `fill_sample_vectors` embeds the ones that have no vector or a vector from another model. `suggest_category` returns the category of the sample closest to a vector. It labels a new piece, and a question that goes into `unanswered`.

## Review and approval

This is the part that decides which students see which answer; design sections 8 and 9 give the why. The code is in `backend/app/`:

- `audience.py`: `Audience`, `within`, `narrower` and `narrowness` (how many of the three fields are not `all`). It also holds `fits` and `audience_params`, the SQL that fits a row to a student. Documents and asking both use them from here.
- `documents/review.py`: editing a pending piece, and the pieces of a document with their matches.
- `documents/approve.py`: `approve`, `withdraw`, `restore` and `lock_document`, the lock that an approval and a table edit share.
- `documents/cell_edits.py`: `apply_edits`, the rules for typing, confirming and splitting a cell. It works on a `Table` only and needs no database.
- `documents/table_edits.py`: `edit_table`, which saves the edits of a block and brings its pieces in line with the table.
- `documents/errors.py`: `DocumentError` and its `Problem`, raised by the files above and by `blocks.py`.
- `api/admin.py`: the admin routes. They read the request, call the functions above, write the event, commit, and turn errors into HTTP statuses.
- `api/audience.py`: `check_audience`, the one check of scheme, semester and branch.

### Audiences

An audience is a scheme, a semester and a branch; each is a real value (`2022`, `5`, `CS`) or `all`. Audience A is within audience B when every field of B is `all` or equal to the field of A. A is narrower than B when it is within B and not the same.

`check_audience` is used by the ask, upload and piece edit routes. A bad value is a 422 with the detail `unknown scheme`, `unknown semester` or `unknown branch`. `all` is allowed for admins and refused for students. The check runs before the file is read or the piece is looked up. Upload sends no branch.

### Before approval

- `GET /api/admin/documents` lists the documents. `to_check` is the sum over the blocks of the document.
- `GET /api/admin/documents/{id}` gives one document with its `pieces` and its `blocks`: only tables, charts and images, by page and position. A block has `id`, `page_no`, `position`, `kind`, `title`, `area`, `has_image`, `to_check` and `table`. Each cell of the table has `check`, the value of `reason`. A piece has `block_id`, the table or chart it was made from, or null.
- `GET /api/admin/blocks/{id}/image` gives the crop of a block as a PNG. It is a 404 `block not found` for an unknown block, and a 404 `image not found` when the block has no crop or the file is gone.
- `PATCH /api/admin/blocks/{id}` edits the cells of a table or chart (see "Editing a table").
- `PATCH /api/admin/chunks/{id}` edits a pending piece: its text, labels or `valid_until`. The audience is checked by `check_audience` and the category against its table. New text is embedded again. `valid_until` is kept as 23:59:59 India time of that day; a day before today is a 422. New text for a piece with a `block_id` is a 409 `edit the table instead`, because the next edit of the table would write over it. The piece row is locked first, because an edit of the table can delete the piece. The reply is the piece with its matches.
- The document detail shows, for each piece, up to 3 (`MATCH_LIMIT`) approved pieces of other documents whose embedding is at least `match_min` similar, closest first. One query reads the matches of all pieces. The reviewer uses them to pick Replace or Update.

### Editing a table

`PATCH /api/admin/blocks/{id}` takes `{"edits": [...]}` with 1 to 500 edits. Each edit names the top left place of a cell with `row` and `column`, and has exactly one of these:

- `text`: the new text, as one line of at most 500 characters. An empty text makes the cell blank. `read` keeps the first text that was read, and is null again when that text comes back. The cell becomes `checked`.
- `checked`, always true: the admin confirms the cell as it is.
- `split`, always true: a joined cell becomes one cell for each place it covered. The first keeps the text and the others are blank. None of them is `checked`, so a blank one shows up as `empty`.

The edits run in order, each on the result of the one before. All are saved, or none. After them `grid` and `to_check` are worked out again. The reply is `{"block", "pieces"}`: the block, and every piece of the block with its matches.

`edit_table` refuses in this order:

1. 404 `block not found`.
2. 422 `only a table or a chart can be edited`.
3. 409 `document is not pending`. This check takes the lock that an approval also takes. The cells and the pieces are read only after it, so an edit and an approval cannot cross.
4. 409 `this table was merged into other text; edit the text` (see "Merged tables").
5. 409 `a newer document replaced part of this table; upload the table again`, when a piece of the block is no longer pending. The search text of the whole table would bring the replaced rows back next to the newer ones.
6. 422 when no cell starts at a place, or when the cell to split is not joined.

**The search text.** When no place of the table has another text than before, the pieces are not touched. Otherwise `table_drafts` makes the drafts again from the stored table, and the pieces of the block are brought in line with them. The admin may have corrected labels or picked an action for a piece, so a piece keeps its id and labels where that is possible:

- A piece whose text is still the same stays as it is.
- In a list or a chart, the other drafts and pieces are paired in order.
- In a timetable grid, a piece is paired only with a draft for the same scheme, semester and branch. What a piece was made for is found with its text in the drafts of the table before the edit. The labels of the piece do not tell this, because the admin may have changed them. A piece whose text is not among these drafts is not paired.
- When a timetable became a list, or a list a timetable, nothing is paired. A table counts as a timetable here when `table_pieces` made its drafts.
- A paired piece gets the new text and vector. A piece without a draft is deleted. A draft without a piece becomes a new pending piece.
- A new timetable piece has its own labels. A new piece of a list takes the labels and `valid_until` of the last piece of that list. Any other new piece has no scheme, semester and branch, and its category is suggested, so the admin fills the labels in.

Only new and changed texts are embedded, in one call.

Two limits:

- In a list, a piece keeps its labels while rows can move to the next piece. An admin who gave the pieces of one list different labels must check them after an edit.
- Another scheme or semester in the header of a timetable makes a new piece, so its `valid_until` must be set again.

### Merged tables

The action Update puts the text of an older piece in front of the new one. Such a piece no longer comes from the table alone, and making it again from the table would lose the older text. So `approve` sets `block_id` to null on all pieces of that block and its `to_check` to 0. After a withdraw and restore the admin edits the text of these pieces. The other actions keep `block_id`.

`edit_table` knows a merged block because it has no piece although its table gives at least one draft. A table with only blank rows has no piece either, but it gives no draft, so it can be edited and then gets its first pieces.

### The actions

`POST /api/admin/documents/{id}/approve` takes exactly one action for every pending piece. All checks run first; if one fails, nothing changes.

- **Skip**: the piece is withdrawn and not used. It comes back for review only if the whole document is withdrawn and restored.
- **Add**: the piece is approved as a new fact.
- **Replace**: the piece takes the place of an approved piece of another document (the target). Its audience must be the same as the target's or narrower.
  - Same audience: the target is marked replaced, and every answer built from the target becomes invalid. The new piece also takes over what the target hid: the target's `chunk_overrides` and `answer_blocks` rows are copied to it. Example: B (for CS) hides A (for everyone), then C, also for CS, replaces B. C hides A from CS too.
  - Narrower audience: the target stays for everyone else. A row in `chunk_overrides` hides it from the narrower audience, and every answer built from the target is blocked for the new piece's audience.
- **Update**: like Replace, but the piece's text becomes the target's text followed by the piece's own text without its title lines. The piece is embedded again. A piece from a table then lets go of its table (see "Merged tables").

After the actions, each newly approved piece is compared with the saved questions of all answers, also hidden ones, so Mark correct or Edit cannot bring one back without its block. When a question is at least `similar_question_min` similar: a wider answer is blocked for the piece's audience, an answer for the same audience becomes invalid and loses its reports, and any other answer is left alone. Only an answer that was valid until then counts as cleared in the reply, so the page does not report an answer that an earlier approval or a withdrawal had already cleared. Then the document is approved.

The reports of the answers made invalid are deleted in the same transaction, also when reports had already hidden the answer, because they were about the old text. The call returns the ids of the answers made invalid and the answers that got a block. The route makes the cache memory forget them after the commit.

### Example (design section 8)

1. "What is the project submission date?" was answered from a document for `all`, so the answer is shared.
2. A CS document with a different date is approved with Add. Its piece is similar to the saved question and narrower than the shared answer, so the shared answer is blocked for CS.
3. A CS student asks. The shared answer is skipped, the search runs, and a new answer is saved for CS.
4. An EC student asks and still gets the shared answer at once.

### Answered questions leave the list

Inside the approve transaction, after the pieces are approved, `_delete_answered` takes each `unanswered` row, uses the vector the row already stores (made when the student asked), and asks pgvector for a piece of this approval, with the same embedding model, that fits the row's audience (the `FITS` rule) and scores `1 - (embedding <=> vector)` of at least `answered_min`. Matching rows are deleted in the same transaction. Only a row with no stored vector, or one from another embedding model, is embedded here with `embed_query`, and the new vector is saved on the row so the next approval embeds nothing for it. An approval that approves no piece embeds nothing. `ApproveResult.answered` holds the `(id, question_text)` pairs deleted, sorted by id; it has `compare=False`, the approve reply does not show it, and the `document.approve` event lists them as `answered`, each as `{"id", "question"}`. The cut-off `answered_min` is 0.72. It was measured on the 80 exam questions in `eval/`: at 0.72 it deletes 28 of the 30 questions a document answers and wrongly deletes 1 of the 50 that no document answers; at 0.65 it wrongly deletes 30 of the 50. The same questions were used to choose it, so the numbers are not an independent test.

### Withdrawing

`POST /api/admin/documents/{id}/withdraw` takes back an approved document. The document and its approved pieces become withdrawn, every answer built from them becomes invalid and loses its reports, and their `chunk_overrides` rows are deleted, so the wider piece they hid reaches everyone again. The `unanswered` list is not touched. Blocks stay, but a block counts only while its piece is approved. `withdraw` returns the answers made invalid and, as `blocked`, every answer that has a block for a piece it withdrew. The route makes memory forget both, so a shared answer reaches the narrower audience again at once.

Correcting or replacing has no undo. A piece that was replaced stays `replaced` when its replacement is withdrawn: withdrawing the newer document does not bring the replaced text back; the questions get the fallback until the admin uploads the right document again. In the example above, withdrawing C leaves B replaced, so CS students see A again.

### Restoring

`POST /api/admin/documents/{id}/restore` puts a withdrawn document back into review. The document and its withdrawn pieces become pending, also the pieces that were skipped at approval. The reply is `{"pieces": <number back in review>}`.

- Nothing reaches a student until the admin approves the document again, with the usual checks and actions.
- A replaced piece stays `replaced`. A document whose pieces are all replaced has nothing to bring back: the call is refused and the document stays withdrawn.
- Each piece keeps its text. A piece approved with Update keeps the merged text, and the admin sees it in the review.
- The `answer_blocks` rows of the pieces that came back are deleted, because the new approval may use other labels or actions and makes its own blocks.
- Answers that became invalid stay invalid. No answer changes, so memory has nothing to forget.

### Errors

The route opens one transaction (`_logged_refusals` in `api/admin.py`) around the action and its event, so both are saved or neither is. The transactions inside `approve`, `withdraw`, `restore` and `ingest` are savepoints of it. A refusal raises `DocumentError(problem, detail)` and changes nothing. The code in `documents/` knows no HTTP status: `PROBLEM_STATUS` in `api/admin.py` is the one place that maps a problem to a status, and the body is `{"detail": detail}`.

| Problem | Status | Example |
|---|---|---|
| `NOT_FOUND` | 404 | document not found |
| `CONFLICT` | 409 | document is not pending |
| `INVALID` | 422 | unknown category |

## Asking

The code is in `backend/app/asking/` and the routes in `backend/app/api/ask.py` and `answers.py`. Design sections 4, 7, 8, 10 and 16 give the why. The owner's rule: keep the number of Nemotron calls to a minimum.

- `ask.py`: `Asker`, the steps below in order.
- `events.py`: `Event`, `Outcome`, the event kinds (`Kind`) and the paths (`Path`), which are the values `query_log` allows.
- `screen.py`: the questions that get a short message and go no further.
- `clean.py`: the cleaned wording, used as the key everywhere.
- `closing.py`: `QUESTION_MARKS`, `ends_asking`, `ClosingRule`, the closing rule of step 1, shared by the asker and `scripts/eval/closing.py`, and `closing_log_data`, the data of its `closing.decision` event.
- `cache.py`: `AnswerCache`, loading saved answers and picking one for a student.
- `retrieve.py`: the search by meaning and by words. `question_words` gives the words of a question, `SEARCH` is the one SQL statement for both lists, and `search` returns a `Found`: the best score and the pieces to send.
- `prompt.py`: the prompt, `holds_blank` (whether a piece has a blank), `reply_schema` (the JSON format the model must use) and `parse_reply`.
- `flight.py`: `SingleFlight`, one model call for many students.
- `store.py`: `Store`, every row written by asking: answers with their sources and blocks, hits, `unanswered`, and `query_log` with its `model.call` and `closing.decision` events. `Asked` holds one question on its way to the model and to the store.

The category router, `dedupe_max` and the token budget of the design are not built, because the test questions did not need them.

### The steps of `Asker.ask`

1. **Screen** (`screen.py`). Empty text, text over `MAX_LENGTH` (500) characters, a greeting, two questions (two groups of question marks with a letter or digit between them, so `exam??` is one question), a semester other than the profile's (`3rd sem`, `sem 3`, `third semester`, `III sem`, `2nd year`) or fewer than 3 words gets a short message with path `clarify`. Replies to students are short and plain and leave out "Please". Nothing is embedded, searched or cached.

   **Closing**. Before the screen, `Asker.ask(question, student, previous_reply=None)` runs `ClosingRule.decide(question, previous_reply)` in `closing.py`, in this order:
   1. Previous reply. When the previous reply, stripped of white space, ends with a question mark of `QUESTION_MARKS`, no message is a closing, not even an emoji one; the rest of the flow runs as usual, so a lone thumbs-up emoji then gets "Type a question.".
   2. Emoji closing. Drop white space, U+FE0F and the skin-tone modifiers U+1F3FB to U+1F3FF from the raw message. If at least one character is left, every character left is in `closing_emoji`, and the raw message has at most `MAX_LENGTH` characters, it is a closing, without the judge. Any other message without a letter or digit keeps the `empty` reply of the screen. The waving hand is left out of `closing_emoji`, because alone it is usually a greeting.
   3. Empty and too long. A message without a letter or digit, or over `MAX_LENGTH`, is never judged; the screen gives its reply.
   4. Question marks. A raw message holding any of `?`, U+00BF, U+061F, U+037E, U+2753, U+2754, U+2047, U+2048, U+2049, U+FF1F and U+FE56 is never a closing.
   5. Score. Otherwise the message is a closing when every score of `closing_judge.member_scores(clean(question))` is `closing_min` (0.6) or above.

   Whatever decides, `Store.log` writes one `closing.decision` event with the decision, the rule behind it and the five scores. If that write fails, the server log gets a warning and nothing else changes ([high-five.md](high-five.md), section 14).

   A closing gets one `fallback` event with kind `closing`, an empty message and path `clarify`, which the page shows as a thumbs-up. When the previous reply, stripped, is the not-found, the not-given or the no-documents message, a closing instead gets `{"kind": "closing_unanswered", "message": "No problem. The exam section can help with that question.", "path": "clarify"}`. Either way there is no search, no model call and no `unanswered` row; the `query_log` row is written as for any question. Any other message goes on to the screen as before.
2. **Clean** (`clean.py`). NFKC, lowercase, single spaces, no trailing `?`, `.` or `!`, and the short forms in `backend/glossary.json` expanded as whole words, longest first. Words such as "not" are never dropped.
3. **Memory** (`cache.py`). The answers saved for the same cleaned wording are taken from memory, or loaded from the database and kept in memory when there are any. `pick` keeps the answers whose audience fits the student, that are not expired and not blocked for the student, and takes the narrowest; two different answers equally narrow is a miss. A hit adds 1 to `hit_count` and answers at once with path `exact`.
4. **Reported**. If the same wording for this student belongs to an answer with `report_limit` reports or more, the student gets the not-found message. The answer stays hidden until an admin edits it or sets it valid, or until an approval or a withdrawal makes it invalid, which deletes its reports, so the next student gets a new answer.
5. **Search** (`retrieve.py`). The question is embedded and the best `top_k` approved pieces the student may see, whose `valid_until` has not passed, are found by cosine similarity. Those at `retrieve_min` or above are sent. A piece is skipped when a `chunk_overrides` row hides it behind an approved piece that fits the student and has not expired. Up to `word_k` more pieces are added by words, under the same rules of who may see a piece (see "The search by words"). When no piece is at `retrieve_min` or above, nothing is sent, also when a word matches, and there are three cases:
   - No approved piece at all fits the student's scheme, semester and branch: the no-documents message; the question goes into `unanswered` only when it holds one of the `exam_words`.
   - The cleaned question holds one of the `exam_words` as a whole word or phrase: the not-found message, and the question goes into `unanswered`.
   - Otherwise: the off-topic message. Nothing is recorded in `unanswered`.

   `unanswered` counts by cleaned wording and audience, and keeps the first wording typed and the category suggested then. A question that misses again after a withdraw comes back as a new row.
6. **One model call** (`prompt.py`). The pieces of step 5 go to Nemotron with today's India date and the student's profile. `&`, `<` and `>` in a piece are escaped, so its text cannot close its own tag. The rules about `row` and `value` are in the prompt only when a piece has a blank (`holds_blank`), because other questions do not need them. `parse_reply` checks the whole reply (see "The reply format") and gives one of four kinds:
   - `answer`: goes on to step 7, unless the value that the model copied is blank (see "A blank value").
   - `not_in_documents`: the not-found message and an `unanswered` row, unless the copied value is blank. Nothing is saved as an answer, so the model is asked again next time.
   - `not_about_exams`: the off-topic message and no `unanswered` row. When the question holds one of the `exam_words`, it is treated like `not_in_documents`.
   - `bad`: the busy message with path `error`. A model error gives the same. Nothing is saved or recorded in `unanswered`, and the text is never shown.

   The prompt also tells the model never to ask the student a question and never to offer more help, so an answer never waits for a follow-up (the owner, 21 Dec). If a reply still ends with a question mark, the closing rule gives the student's next message a text reply.
7. **Save**. In one transaction the cited pieces are locked `for share`; if one is no longer approved, nothing is saved. The answer's audience takes the student's value for each of scheme, semester and branch where any sent piece, or any piece that blocked a cached answer for this student, is not `all`. An answer already saved for that audience and wording is rewritten in place and its reports are deleted, unless an admin wrote it (`is_manual`). Two saves of the same audience and wording run one after the other: each takes a lock on that key first, so the second finds the first's answer and rewrites it. The category is the most common one of the cited pieces. `expires_at` is the earliest `valid_until` of the cited pieces, or the coming midnight India time if the wording holds today, tomorrow, tonight, next, upcoming or this week and that is earlier. Each approved piece narrower than the answer and at least `similar_question_min` similar to the question adds a block. After the commit the wording's answers are loaded into memory again.

Every question writes one `query_log` row: the text as typed, the profile, the path, the `kind` of the message (null for an answer), the number of model calls, the best score by meaning among all pieces the student may see, the answer id and the time taken. It is written before the student gets the reply, so a student who leaves early is still counted.

### The search by words

Subject codes and names have little meaning for the embedding model, so their piece could be missing from the best `top_k`. Why this way was chosen, and the measurements, are in [stack-research.md](stack-research.md), section 10.

1. `question_words` cleans the question and takes every run of 3 or more letters and digits, each once. The query drops grammar words such as "the" and "when" with PostgreSQL's own English list.
2. The text of each piece the student may see is split into words in the same statement. Nothing is stored.
3. A word with a digit matches only the same word, because BCS501 and BCS502 are two exams. Any other word matches the same word (1) or a word whose `similarity` of `pg_trgm` is at least `word_match_min` (with that number). For each piece and each asked word the best match counts.
4. A word of the question weighs `ln(1 + visible pieces / pieces that hold a match)`, so a subject code counts more than "exam". The points of a piece are the sum of match times weight.
5. The `word_k` pieces with the most points that are not sent by meaning are added, whatever their own score is.
6. All pieces that are sent are put in order, half by score and half by points, each scaled from 0 to 1, so lines with the same subject name stand together at the top.

Each different word is compared only once. Comparing with the whole text of each piece took seconds at 2,000 pieces. Both lists come from one statement, so they see the same moment.

Not built: a code typed with a space or a dash ("BCS 501"), "supply" for supplementary, a stored list of words (worth it above about 5,000 pieces), and other languages than English.

### The reply format

`reply_schema(count, blanks)` describes the three shapes a reply may have, with the source numbers limited to the pieces that were sent. `matches` is in both shapes about exams. `row` and `value` are in it only when `blanks` is true, which means that a piece has a blank. The service makes the model keep to it.

| Shape | Kind |
|---|---|
| `{"about_exams": false}` | `not_about_exams` |
| `{"about_exams": true, "matches": [], "row": "Date: not given; Fee: 500.", "value": "not given", "found": false}` | `not_in_documents` |
| `{"about_exams": true, "matches": ["1: BCS501: 5 January 2027", "3: BCS511: 7 January 2027"], "row": "", "value": "", "found": true, "sources": [1, 3], "answer": "..."}` | `answer` |

`parse_reply` trusts none of it and checks the reply again. Text that is not JSON, a missing field, a wrong type (`1` is not `true`, and `true` is not the number 1), a blank answer, no sources or a source outside the pieces sent gives `bad`. Sources keep their order without repeats.

`matches` holds at most 8 table lines with the name or code the student asks about, each as piece number, subject code and detail. One subject name often stands in several lines with different codes and dates. The model writes this list before it answers, so the answer gives every date with its code and not only the first one. Nothing else uses the list, so `parse_reply` takes no notice of it: a missing or wrong `matches` never makes a reply `bad`.

`row` is the line of a table that is about the thing asked about, copied word for word, or empty when there is none. For two subjects it holds two lines. `value` is only the detail the student wants, copied from the pieces; two details have a semicolon between them. The model copies both before it decides `found`, so it looks at the right row and does not mix it up with a blank in another row. `parse_reply` keeps them for `answer` and `not_in_documents`. A missing `row` or `value`, or one that is not a string, counts as empty and never makes the reply `bad`.

### A blank value

`Asker` decides from `value`, not from `found` or the answer, because the model often answers "the date is not given" as if it were an answer.

1. At least one line of `row` must hold a blank (`has_blank`) and must be a whole line of a piece that was sent. If not, `value` does not count. The app checks this itself, because the model cannot be trusted to copy a row that is there. Before the comparison `unescaped` turns `&amp;`, `&lt;` and `&gt;` back into `&`, `<` and `>`, and every run of white space counts as one space.
2. `value` is split at `;`. Of each part only the text after the last `: ` counts, without white space, full stops and quote marks around it. Empty parts are left out. A part is blank when it is "not given", in any case.
3. All parts are blank: the student gets "The document does not give this detail. Please ask the exam section." (kind `not_given`, path `fallback`), and the question goes into `unanswered`. This holds for `answer` and for `not_in_documents`. Nothing is saved as an answer.
4. Only some parts are blank in an `answer`: " Please ask the exam section for the missing detail." is added, unless the answer already names the exam section. The answer is then saved, sent and cached with that sentence.
5. Everything else goes on as its kind says. A `not_in_documents` reply whose value is not all blank is a missing document.

Known limit: the app cannot check that `value` comes from the right column. It also cannot use `value` when the model changed a word of the row; an `answer` is then shown as the model wrote it.

### The answer model

`AnswerModel.reply(system, user, schema, calls)` returns the whole reply text or raises `ModelError`. `NvidiaAnswerModel` streams from the service, so that it notices silence. The temperature is 0 (`TEMPERATURE`), so the same question gets the same reply as far as possible. A reply may have 2,048 tokens (`MAX_ANSWER_TOKENS`), because a long list of matches was cut off at 1,024.

- The main model gets 4 seconds (`MAIN_SILENCE_SECONDS`) to connect and between any two pieces of data. The backup gets 20 (`BACKUP_SILENCE_SECONDS`).
- When the main model fails or is silent, also halfway, its text is dropped and the backup gets the same request once. When both fail, `ModelError` is raised.
- Each attempt adds one `ModelCall` to `calls`: the model, the milliseconds to the first text (or null), the total milliseconds, and the error. The error is the class name and the HTTP status when there is one, such as `InternalServerError 503`. It never holds the message of the error.

### Single flight

Only one model call runs at a time for the same student audience and cleaned wording. Another student asking the same while it runs waits up to `flight_wait_seconds` and gets the same result: one `token` with the whole answer and the same `done`, or the same message. Its `query_log` row has 0 model calls. A student who arrives just after the call ended finds the saved answer in memory instead of calling again. If the call fails, its reply is bad or the wait runs out, the waiting students get the busy message.

### Many students at once

A question holds one of `ask_slots` (200) places from its first step to its last, and runs in a thread of its own, not in the web server's shared pool of 40. The student whose model call is running therefore never loses its thread to the students who wait for that call. Question 201 waits for a free place. `backend/tests/test_ask_load.py` checks 60 students at once, and `backend/scripts/eval/speed.py` checks 50 on a running server.

### Events

`POST /api/ask` takes `{"question", "scheme", "semester", "branch"}` and an optional `previous_reply`: the text of the reply just before, a string or null, at most 4000 characters (`MAX_PREVIOUS_REPLY_LENGTH`; longer is a 422). Scheme, semester and branch are checked before the stream starts, so a bad value is a 422 and never a broken stream. There are two length limits: over 500 characters (`MAX_LENGTH`) the student gets the friendly message, and over 2000 (`MAX_REQUEST_LENGTH`) the request is a 422, which keeps a huge text out of `query_log`. The response is server-sent events; each event's name is its kind and its data is JSON:

| Event | Data |
|---|---|
| `token` | `{"text"}`: the whole answer, in one event, for a new answer as for a saved or shared one |
| `done` | `{"answer_id", "answer", "sources", "path"}`; `answer_id` is null when nothing was saved; each source is `{"title", "issued_on", "page_no"}` with `issued_on` as `YYYY-MM-DD` or null, plus `"sample": true` only when its document is a sample; path `exact` or `new` |
| `fallback` | `{"kind", "message", "path"}`; kind is one of the screen kinds, `closing` (with an empty message), `closing_unanswered`, `not_found`, `not_given`, `off_topic`, `no_documents` or `error`; path `clarify`, `fallback` or `error` |

### Calls (design section 4)

| Case | Calls |
|---|---|
| A message that only closes the chat | 0 |
| Same wording again, also after a restart | 0 |
| Nothing relevant in the documents | 0 |
| Many students ask the same new question at once | 1 for all |
| New wording or new question | 1 |
| The main model fails or is silent for 4 seconds | 1 more, to the backup model |
| Document approved, answers become invalid | 0. Each is rewritten only when a student asks again |
| Labelling an uploaded document | 0 |

### Memory

`AnswerCache` keeps up to `cache_size` answers grouped by cleaned wording, under one lock. When it is full, the groups with the lowest total `hit_count` leave first; they stay in the database. Approve and withdraw call `forget` with the answers they made invalid or blocked, after the commit. Memory is never cleared as a whole. Answers loaded before a forget are not kept: `forget` moves a counter, and a load that started before the move drops its wording from memory instead of storing it.

### Closing messages

The closing judge is the port `ClosingJudge` in `adapters/ports.py`, with `member_scores(text)`, the score of each network from 0 to 1, `score(text)`, the lowest of them, and `version`, which names the weights in use. The real one is `StoredClosingJudge` in `adapters/closing_judge.py`, which runs the High Five model. It holds a `ClosingModel`, whose `member_scores` runs the five networks as one stacked array operation. Each message costs one embedding.

`build_parts` in `parts.py` loads `backend/models/high-five/weights.npz` with `ClosingModel.load` when it builds the real parts. The file is a numpy file of float32 arrays, read without pickle, that also holds the embedding model the weights were made for and the SHA-256 digest of the examples file. A missing file stops the start with `FileNotFoundError`, and a file made for another embedding model stops it with `ValueError`. The server never trains.

`scripts/train/closing.py` trains the model and writes that file. `scripts/eval/closing.py` scores every row of `eval/closing-test.json` with `ClosingRule`, the same rule as the asker without a previous reply, and prints the wrong thumbs-ups with their texts, the closings caught and the times; it then prints how many of the test complaints in `eval/closing-complaints.json` and how many examples that need a reply would get the thumbs-up. `scripts/eval/closing_log.py` lists the logged thumbs-ups and the messages where the five networks disagreed, so the wrong ones can be marked. The model, its data, its training, how to retrain and its results are in [high-five.md](high-five.md).

### Reports and the admin answer routes

- `POST /api/answers/{id}/report` with `{"session_id"}` counts one report per session, only while the answer is valid: a report on a hidden answer is not stored, and the reply gives the count as it is. At `report_limit` reports the answer becomes invalid and leaves memory.
- `GET /api/admin/unanswered` lists the exam questions that no document answers, each with its `category` (or null). The most asked come first, then the lowest id.
- `DELETE /api/admin/unanswered/{id}` removes one of them: 204 with no body, or 404 `question not found`. If a student asks it again and there is still no answer, it comes back with a count of 1.
- `GET /api/admin/answers` lists all answers, newest first; with `?reported=true` only reported ones, most reported first.
- `PATCH /api/admin/answers/{id}` takes `answer_text` or `is_valid`; both together are a 422 and change nothing. New text makes the answer manual and valid. New text or `is_valid` true deletes its reports. `is_valid` true makes the answer valid only when all its source pieces are still approved, or when an admin wrote it. Otherwise its reports are deleted, it stays hidden, and the next student who asks gets a new answer. The answer leaves memory.

## Event log

Every admin action, every report, every model call and every closing decision writes one row in `events` through `write` in `backend/app/event_log.py`. A new admin action does the same.

| `event_name` | Actor | Target | `data` on success |
|---|---|---|---|
| `document.upload` | admin | document | `title`, `pieces` |
| `document.approve` | admin | document | `actions` (how many of each action), `cleared` and `blocked` (answer ids), `answered` (the open questions this approval deleted, each as `{"id", "question"}`) |
| `document.withdraw` | admin | document | `cleared`, `blocked` |
| `document.restore` | admin | document | `pieces` |
| `piece.edit` | admin | piece | `fields`, the names of the fields sent |
| `table.edit` | admin | block | `edits`, each as `{"row", "column", "action", "old", "new"}`: `action` is `text`, `checked` or `split`, and `old` and `new` are the text of the cell before and after |
| `answer.edit`, `answer.mark_correct`, `answer.hide` | admin | answer | empty |
| `answer.report` | student | answer | `reports`, the count so far |
| `unanswered.done` | admin | question, the id in `unanswered` | `asked_count` |
| `model.call` | system | question, the id in `query_log` | the fields of `ModelCall`; outcome `failure` when `error` is set |
| `closing.decision` | system | question, the id in `query_log` | `original`, `cleaned`, `rule`, `scores`, `votes`, `cut_off`, `decision`, `model_version` |

- The event of an action that worked is written in the transaction of that action. If the event cannot be written, the action does not happen.
- A refused action is rolled back, then its event is written on its own with outcome `failure` and `{"reason": <the detail of the reply>}`. This covers a refused file type and every `DocumentError` of approve, withdraw, restore, piece edit and table edit, with the id from the URL as target.
- These write no event: a request refused by validation (pydantic or `check_audience`), a file that is too large, a 404 on an answer or an `unanswered` row, a second report from the same session, and a report on a hidden answer.
- `closing.decision` holds the student's message, as `query_log` does, so a wrong thumbs-up can be reviewed. `document.approve` holds the open questions it answered. `table.edit` holds the text of the edited cells, so a wrong correction can be found. No other event holds the text of a question, an answer or a piece.

## How to swap a part

1. Write a class that fits the interface in `adapters/ports.py`.
2. Put it in the matching file in `adapters/` (a fake goes in `fakes.py`).
3. Change the one line for it in `build_parts` in `parts.py`.

No caller changes, because callers only use the interface.

The closing judge (`ClosingJudge`) is swapped the same way. The fake, `FakeClosingJudge(scores)`, takes one score for all five networks or a tuple of five for each text, and gives 0 for any other text, so the fake parts never give a thumbs-up.
