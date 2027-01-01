# Design system

18 December 2026. The look of the exam help app, taken from an approved sample. Every page is built from the five files in `frontend/src/styles/`. Light theme only. No gradients. No dark mode.

## How to use it

Import the files once, in this order, in the app's entry file, after the Doto font (`import "@fontsource-variable/doto/full.css";`):

```ts
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import "./styles/pages.css";
import "./styles/admin.css";
```

- `tokens.css` holds every colour, size, radius and timing. No other file may name a colour.
- `base.css` holds the reset and the rules for body, headings, links, focus and reduced motion.
- `components.css` holds the classes below.
- `pages.css` holds page layout that has no class below. It uses tokens only and sits outside the layers.
- `admin.css` holds the admin page layout and the admin classes below. It uses tokens only and sits outside the layers.
- The styles sit in cascade layers (`reset`, `base`, `components`). Page CSS written outside a layer always wins over them, so a page can adjust a class without a specificity fight.
- The one exception to "icons, never emoji" is the closing reaction, the thumbs-up emoji on the student's bubble (`.msg-reaction`), which the owner asked for like a WhatsApp reaction.
- Icons come from `lucide-react`. An icon inside a pill, an icon button, a source line or the file drop sizes itself to the text.

## Principles

Ideas are taken as patterns. No logo, font, image or product name of Apple or Nothing is used.

### From Apple

| Principle | Rule in the CSS |
|---|---|
| Clarity | One text font (`--font-text`, the system font). Body text is 17px (`--text-body`) with 1.5 line height. Headings are weight 600 with tight tracking and `text-wrap: balance`. Every text pair meets WCAG AA. |
| Deference to content | The answer has no bubble: `.msg-answer` is plain text on the page. Only the student's own words get a surface (`.msg-student`). Cards have no border and no shadow. Buttons are black or clear, never coloured. |
| Depth through layering | Three layers only: page (`--bg`), card (`--card`), and raised (`--shadow-raised`, used once, on the chosen part of `.segmented`). The `.nav` bar is see-through with a blur, so content passes under it. |
| Generous space | Spacing comes only from the scale `--space-1` to `--space-8`. Card padding grows with the screen (`--space-card`). Text lines stop at `--measure` (38rem). Every control is at least 44px high (`--target`). |

### From Nothing

| Principle | Rule in the CSS |
|---|---|
| Dot-matrix accents | The Doto dot font (`.dots`, with `ROND` at 100) is used only for the brand. The streaming caret and the badge mark are dots too. |
| Monochrome with one red | All surfaces and text are warm black, grey and off-white. `--red` is the only colour. It marks one thing at a time: the accent dot, the focus ring, an error, the fallback, a withdrawn document. |
| Precise grids | `.tiles` is a strict two-column grid with one gap (`--space-4`). The table head uses a hard ink rule line. `.table .num` uses tabular figures so numbers line up. |

## Tokens

| Group | Tokens |
|---|---|
| Colour | `--bg` page, `--card` surface, `--ink` text and primary buttons, `--ink-hover` primary button on hover, `--soft` secondary text, `--line` hairlines and quiet fills, `--field` field borders, `--red` the one accent, `--red-wash` a light red fill mixed from `--red` and `--card`, behind a table cell to check |
| Font | `--font-text`, `--font-dots` (Doto Variable) |
| Text size | `--text-xs` 13px, `--text-s` 14px, `--text-m` 16px, `--text-body` 17px, `--text-l` answer and lead text, `--text-xl` section heading, `--text-2xl` page heading, `--text-3xl` landing hero, 40px on a phone up to 64px from 1280px wide. The last four grow with the screen through `clamp()`. Each step is about 1.3 to 1.45 times the one below it (44px page heading, 64px hero), so the hero is the largest text on the page without filling the first screen. |
| Dot size | `--text-brand`, for the brand only. At 36px and weight 900 the dots of the font are large enough to read at a glance; at 24px they rendered thin and grey. |
| Line and tracking | `--leading-body`, `--leading-heading`, `--tracking-heading`, `--leading-subheading` and `--tracking-subheading` for `h3`, `--tracking-dots` for `.dots`, `--tracking-label` for the table head |
| Space | `--space-1` 4px, `--space-2` 8px, `--space-3` 12px, `--space-4` 16px, `--space-5` 24px, `--space-6` 32px, `--space-7` 48px, `--space-8` 72px, `--space-card` |
| Radius | `--radius-s` 8px, `--radius-m` 14px fields, `--radius-l` 20px bubbles and small cards, `--radius-xl` 28px cards, `--radius-pill` |
| Piece text | `--piece-text` 7.5rem, the highest size of a piece's text box before it scrolls inside; other text boxes keep 20 lines |
| Control size | `--target` 44px smallest target, `--control` 48px, `--control-l` 56px, `--bar` 72px the smallest height of the approve bar, `--control-min` 7rem the least width of the Upload button, `--arrow-step` 3px the step between the dots of the dropdown arrow |
| Frosted bar | `--bar-fill` the page colour at 82% and `--bar-blur` a 16px blur, used by `.nav` and `.approve-bar` |
| Weight | `--weight-medium` 500 |
| Layout | `--page-wide` 70rem, `--page-narrow` 52rem, `--page-gutter`, `--measure` |
| Shadow | `--shadow-raised` |
| Motion | `--dur-fast` 120ms press, `--dur` 180ms hover, `--dur-enter` 320ms a new message fading in, `--dur-slow` 900ms caret blink and one round of the waiting dots, `--ease-out` |
| Disabled | `--disabled-opacity` 0.45, used by every dimmed control: disabled pill, quiet button, field and segment |
| Focus | `--focus-ring` 3px red outline, `--focus-offset`; `--focus-ring-field` 2px ink outline for text fields and dropdowns, `--focus-offset-field` (0, so the outline joins the border) |

## Components

### Layout

| Class | Use |
|---|---|
| `.shell`, `.shell-main` | On the page root and its main part. The page fills the screen and the footer stays at the bottom. |
| `.shell-chat` | Add to `.shell` on the chat page. The page is exactly one screen high and only `.shell-main` (the chat log) scrolls. |
| `.page` | Centres content at 70rem with side gutters. Add `.page-narrow` for the chat column (52rem). |
| `.stack` | Even vertical gaps between children. Set `--stack-gap` to change the gap. |
| `.nav`, `.nav-inner` | The sticky top bar. Put `.page` and `.nav-inner` on the inner element. |
| `.nav-links`, `.nav-link` | Links in the bar (admin sections). Mark the open one with `aria-current="page"`. |
| `.tiles` | The two-column grid of the landing page. A child takes one column. One column under 44rem. |
| `.split` | Two equal columns that fall to one when narrow. Use for the scanned page beside its text pieces. Add `.split-sticky` to the side that should stay in view. |
| `.frame` | A hairline frame around the scanned page image. |

### Text and display

| Class | Use |
|---|---|
| `.soft` | Secondary text. |
| `.visually-hidden` | Text or inputs for screen readers only. |
| `.dots` | The dot font. Always with a size class or `.brand`. Keep it to a few large words or numbers. |
| `.dots-accent` | One red character inside dot text, such as the full stop. |
| `.brand` | The "exam help." link in the bar. Use with `.dots`. The red full stop is decoration and has `aria-hidden="true"`, so the link is read as "exam help". |

### Buttons

| Class | Use |
|---|---|
| `.pill` | The primary action. One per view. Works on `<button>` and `<a>`. |
| `.pill.pill-secondary` | A second action beside a primary one. |
| `.pill.pill-quiet` | A low-key action, such as Cancel. |
| `.pill.pill-small` | 44px high, for table rows. |
| `.pill.pill-large` | 56px high, beside `.input-pill`. |
| `.pill.pill-large.pill-round` | A 56px circle with one icon and no word: the chat's send button. Always give it an `aria-label`. |
| `.quiet-button` | A small underlined text button in the soft colour, 44px high, with an optional icon before the text: "Change" beside the folded profile, "Wrong answer?" under an answer. For a second-rank action that must not compete with the one filled button of the view. |
| `.chip`, `.chips` | A sample question the student can tap. `.chips` is the wrapping row. Under 37.5rem (600px) it is one row that scrolls sideways: no wrap, no visible scrollbar, each chip snaps to the start edge, and the row runs to both screen edges so a cut chip shows there is more. The row has 8px of padding above and below so the focus ring of a chip is not clipped. |

Disabled buttons use the `disabled` attribute or `aria-disabled="true"`.

### Fields

| Class | Use |
|---|---|
| `.field` | Wraps one label, one control and an optional hint or error. |
| `.field-row` | Fields side by side that wrap when narrow: the three profile dropdowns, the four label fields of a piece. |
| `.label` | The visible label above a control. |
| `.input` | Text input. On a `<textarea>` it becomes a tall box that grows with its text (`field-sizing: content`) up to 20 lines, then scrolls. Browsers without `field-sizing` keep the fixed box, which the user can drag taller. |
| `.select` | A native dropdown with our own arrow: five dots in a V, drawn with gradients in the text colour. A long value ends in an ellipsis. On a desktop browser that supports `appearance: base-select`, the open list looks like our cards: card colour, a hairline border, `--radius-m`, `--space-2` of padding and the raised shadow; the option under the pointer takes the page colour, and the chosen option is marked with an ink dot in place of the tick. The rules sit inside `@supports (appearance: base-select)` and `@media (pointer: fine)`, so a phone keeps its own picker and a browser without support keeps its own list. The markup and the option texts are the same in every case. |
| `.input-pill` | Add to `.input` for the question box. Its label is `.visually-hidden` and a placeholder says what to ask. |
| `.hint`, `.error` | Help text and error text under a control. Link it with `aria-describedby`. An error also needs an icon or words, not only red. |
| `.file-drop` | The upload area: one row, `--control-l` high, with the icon and one line of text. It is a `<label>` around a `.visually-hidden` file input. Set `data-dragging="true"` while a file is dragged over it. Once a file is chosen, add a `.file-name` span with its name: the border turns solid ink, the row takes the page colour, the name comes first in bold and the prompt sentence gives way to one small word, "Replace". The sentence asked for what the admin had just done. |

A control turns red after a wrong entry (`:user-invalid`) or when it has `aria-invalid="true"`. Use the second for "pick your branch first".

### Chat

| Class | Use |
|---|---|
| `.msg` | Every message. Sets the width and the gap. |
| `.msg.msg-student` | The student's question, in a card bubble on the right. |
| `.msg.msg-answer` | The answer, as plain text on the left. Its first paragraph is larger. |
| `.msg-note` | A small soft line inside a message: the profile under a question. It shows only when that question's profile differs from the question before it, so it marks a change and is not repeated noise. |
| `.msg-source` | The row under an answer, below a hairline: a document icon, the source text in `.msg-source-text`, and at the right end the report button, a `.quiet-button` with the flag icon and the text "Wrong answer?". The button is disabled while the report is sent. After a good report it is replaced by `.report-done`: a check icon and "Reported". A failed report keeps the button and adds "Not reported. Try again." (`.error.report-failed`) on its own line under the row. An answer with no source keeps the row for the button alone. |
| `.msg.msg-fallback` | A reply that is not an answer, such as "Sorry, I am not sure about this. Please ask the exam section." A hairline box with a soft info icon and normal text: saying "not in the documents" is the product keeping its promise, so it must not look like a crash. Add `.msg-error` only for a real failure (the request failed, or the backend sent the kind `error`): a red edge and a red alert icon. |
| `.waiting` | Three dots shown between Send and the first word of the answer. The red one steps from dot to dot. A `<span aria-hidden="true">` holding three empty spans: it has no text and screen readers skip it. |
| `.caret` | The red dot at the end of an answer between its text and its source. The backend sends the text in one piece, so it shows only for a moment. An empty `<span aria-hidden="true">`. It takes the place of `.waiting` at the first word. Remove it when the answer is done. |

### Admin

| Class | Use |
|---|---|
| `.card` | A surface for one group of content. `.card-tight` has less padding, for one text piece. |
| `.segmented` | Pick one of two to five choices, such as add, replace or update. It is a `<fieldset>` of labels, each holding a `.visually-hidden` radio input and its text. A label whose input is disabled is dimmed and shows the not-allowed cursor. |
| `.table-wrap`, `.table` | Data tables: documents, unanswered questions, reported answers. Give the wrapper `tabindex="0"`, `role="region"` and a name. Cells stay on one line and the wrapper scrolls sideways; put `.wrap` on a cell with long text and `.num` on a number cell. Add `.table-cards` to the wrapper to stack the rows on a narrow screen: see "Documents, phone" under Page rules. |
| `.badge` | A document or piece status. Add `.badge-pending` (black, the loud one, because a pending document needs work), `.badge-approved` (soft text, no fill, because most rows are approved and a black pill on every row said nothing), `.badge-replaced` (grey) or `.badge-withdrawn` (red outline). `badge-withdrawn` also marks a hidden answer. The word is always shown. |
| `.page-picker` | The page numbers above the scanned page. A `<fieldset>` whose visible `<legend class="label">` says "Page", followed by a `.segmented` holding the numbers. The legend floats, so it sits on the same line as the numbers. |
| `.approve-bar` | The bar at the bottom of the review page. It holds one line of text on the left (`.approve-bar-text`: the "pieces to fix" link, the withdraw warning, the result or a failure) and the action on the right (Approve, Withdraw and its confirm buttons, or Restore). It is `position: sticky` at the bottom edge, so the action is on screen at every scroll position. See "Review" under Page rules. |
| `.piece` | One reviewed text piece or reported answer, on a `.card-tight`. `.piece-meta` is its top row (page, status, notes) and `.piece-actions` its row of buttons. |
| `.match-list`, `.match`, `.match-head`, `.match-pick`, `.match-title`, `.match-text` | The similar approved pieces under a piece. `.match-head` is the title row with the similarity at its end. `.match-pick` wraps the radio that chooses the target of Replace or Update. |
| `.file-name` | The chosen file's name inside `.file-drop`. |
| `.block`, `.block-head`, `.block-title` | The card of one table, chart or picture, its top row and its title with the kind's icon. A `.piece` inside it is set off by a hairline, not a second card, and has no "Page 1" line, because the outline shows the place. |
| `.todo`, `.todo-done` | A count of things to check with a red alert icon. Add `.todo-done` for the soft state with nothing to do. |
| `.crop` | The picture of a block as cut from the page, at most 15rem high. |
| `.read-wrap`, `.read` | The table as read, in a region that scrolls sideways inside the card. |
| `.cell`, `.flag` | The content of one table cell. It is a button while the document is pending and fills the whole cell. `.flag` is a note with the red alert icon. A cell with `data-check` has the `--red-wash` fill. Cells that are off are not dimmed. |
| `.editor`, `.split-actions` | The editor of one cell, under its table, and its split buttons. |
| `.search-text` | The closed "Text for search" of a block's piece, with an arrow that turns. |
| `.sheet`, `.page-mark` | The frame that is exactly as large as the page picture, and the red outline of a block on it. |
| `.admin-page`, `.admin-head`, `.admin-upload-fields` | Admin page spacing: the page, the title block and the upload fields grid. |

### Page rules

- Landing: one `.pill` in the whole page, the hero's "Take a demo". The bar holds only the brand. A second copy of the same pill in the bar put two identical black buttons in one screen and broke the rule of one primary action per view.
- Landing hero: two columns from 60rem wide, in the ratio 5 to 6: the heading (`--text-3xl`), the lead and "Take a demo" on the left; the sample answer card on the right, centred on the text. The right column is the wider one so the sample answer stays on one line. At 1280 by 800 the hero ends at 565px, so the claim, the proof and the action are all in the first screen, with the headings of both tiles under them. Under 60rem the card moves below the text.
- Landing sample tile: it is built from the chat's own classes (`.msg.msg-student`, `.msg.msg-answer`, `.msg-source` with the document icon), so the tile and a real answer look the same. It has no report button, because nothing can be reported. Inside the tile the question bubble takes the page colour (`--bg`), because the tile itself is a card.
- Chat, before the first question: one block in this order: heading, the three profile dropdowns, the question box with the round send button, the sample questions. The line "Answers depend on scheme, semester and branch." shows under the heading only while one of the three is empty; it gives the reason the dropdowns are there, and with a full profile it would say nothing. The Branch column is three times as wide as the other two and a dropdown never wraps its value, so the row stays one height. The free space of the screen is split two parts above the block and one part below, so the block sits in the lower middle and nothing but the brand is at the top. The bar has no links; the brand is the way home.
- Chat, after the first question: the moment the question appears in the log, the dropdowns are removed and `ProfileLine` shows one soft line in their place, such as "2022 · Semester 5 · CS", with a "Change" `.quiet-button` beside it (`.profile-line`). The profile is touched once, so it should not take a quarter of the screen from the answers. "Change" puts the dropdowns back and moves focus to Scheme; they stay until the next question is sent, then fold again with the new values. The heading, its line and the sample questions go, and the log takes all the other space and scrolls.
- Landing footer: the disclaimer on the left and a quiet "Admin" link to `/admin` on the right. The link is on the landing page only, not in the shared bar, so a student in the chat never sees it.
- Not found: the shared bar, then the heading and "Go home" centred in the rest of the screen, so the page reads as part of the site.
- The dropdowns sit directly above the question box because they decide what the question means. Sending with an empty profile moves focus to the first empty dropdown.
- Chat, under 37.5rem: the three sample questions are one row that scrolls sideways, so the empty chat is shorter (the row is 60px high at 390px, where three wrapped rows took 148px).
- Chat, under 52rem: scheme and semester share a row and branch takes a full row, so every chosen value can be read. The question box is at least 270px wide at 390px.
- Review: the category dropdown of a piece takes a full row, because category names are long.
- Review, approve bar: the bar looks the same stuck and not stuck. It has no stuck style, because a size change on a bar stuck to the bottom makes the page jump and scroll anchoring cannot correct it. Its smallest height is `--bar`; on a phone the withdraw warning wraps above its two buttons and the bar grows. The page sets `scroll-padding-block-end` to `--bar` plus `--space-4` while the bar is there, so a field that gets keyboard focus scrolls to above the bar, never under it. The bar is not shown for a replaced document unless there is a result or a failure to show; a withdrawn document shows Restore.
- Review, errors: a label that must be checked shows one red mark, the alert icon in front of its message ("Pick a branch"). The dropdown keeps its normal border and the message is in ink. A red border, a red sentence and a red icon on every field gave six red marks for one bad piece and broke "one red at a time". The word "Pick" in the dropdown, the icon and the message carry the error, so it never depends on colour; `aria-invalid` and `aria-describedby` stay on the dropdown. This look is scoped to `.piece`; other forms keep the red border.
- Review, pieces to fix: the approve bar says "1 piece to fix" or "2 pieces to fix" as a link to the first piece that blocks Approve. The link moves focus to the piece (an `article` with `tabindex="-1"`), which shows no focus ring, as `main` does, and scrolls to below the top bar and above the approve bar. A piece with a match of 90% or more starts with no action picked and says "Pick an action" in the same message style as a missing label, in place of the help line. The Save button shows only while the piece has an unsaved change; after a save the focus goes to the piece. The text box of a piece is at most `--piece-text` high and scrolls inside, so the labels and the action of the first piece are above the approve bar at 1280 by 800.
- Review, badges: a piece shows a status badge only when its status differs from the document's, for example a replaced piece in an approved document. The same badge on every piece only repeated the heading.
- Admin dates: every date an admin page shows is written in words, "2 Nov 2026": the day with no leading zero, a three-letter month and the full year. `dateInWords` in `frontend/src/components/admin/shared.tsx` does it by splitting the date string, so it never passes through a time zone and can never show the day before or after.
- Admin, loading: while its data loads, each admin page shows the `.waiting` dots (the `Waiting` component in `frontend/src/components/Waiting.tsx`), with `aria-hidden="true"` and no text. On the review page the dots take the place of the content. On the documents page they sit where the table will be. On the questions page one group sits under the title until both lists are there; each section, with its heading and count, appears when its list arrives.
- Documents, upload: the upload card is `.card.card-tight`. From 60rem wide, the four fields and the Upload button are one row (`.admin-upload-fields` with `.admin-upload-submit` as the fifth column). The fields share the row's three lines (label, control, message) through `subgrid`, so a message under one field does not move the other controls and the button stays level with the controls. Below 60rem the fields wrap and the button takes its own row. At 1280 by 800 six table rows are in the first screen (two before, when the drop area was 176px high). Scheme and Semester start on "Pick" and must be chosen, because a forgotten "All" sent a one-scheme circular to every student without a word. Upload with fields missing marks every missing field, puts its text under it and moves focus to the first one. While the file is read the button says "Reading" and is disabled; the button has a fixed least width (7rem), so the row is the same height and the fields the same width idle and busy (75px high at both desktop sizes). The upload failure and the list failure are one plain sentence each in `role="alert"`.
- Documents, order: pending documents come first, then the rest, each group in the server's order, so the work is at the top.
- Questions, sections: each list is an `.admin-section` with an `.admin-section-head` h2 at `--text-l`, so the page title is the only large heading. The count follows the words inside the h2 in the text font, at the heading's size and in the soft colour ("Reported answers 3", "Unanswered 10"); the dot font was dropped here because its "0" read as a diamond; it shows how much work waits and that a second list exists below the fold. An empty list keeps its heading with 0 and shows "None.".
- Questions, answer card (`.answer`): the question is the largest text (`.answer-question`, `--text-l`, weight 600). Above it one small meta line holds the report count in bold, the "Hidden" badge and the audience in soft text as "2022 · Sem 5 · CS" (`audienceInShort` in `frontend/src/components/audience.ts`; "All students" when nothing narrows it). A card with no saved question shows "No question saved" in soft colour and normal weight, so it does not read as a question. The answer is held to `--measure`. "Mark correct" is filled, "Edit" is `.pill-secondary` and "Hide" is `.pill-quiet`. In edit mode the card shows only "Save" (filled) and "Cancel", because "Mark correct" there threw the edit away; the textarea takes the focus and has its name "Answer" as `aria-label` with no visible label, since it sits where the answer was.
- Questions, saved line: after a good Save of an edit the card leaves the list, so a `role="status"` line (`.saved-line`) under the heading says "Saved. Students see this answer now.". It does not show after Mark correct or Hide.
- Questions, unanswered table: the region takes its name from the h2 with `aria-labelledby`. The Question column head is `.visually-hidden`; Scheme, Sem, Branch and Times asked are narrow columns of bare values ("all" is shown as "All") and the question takes the rest of the width. The last cell of each row holds a quiet "Done" button (`.quiet-button`, named "Done: <question>" for screen readers) under a `.visually-hidden` "Action" head. The button is disabled while its request runs and the row leaves only after the server agrees. A failure leaves the row and shows "Could not remove it. Try again." (`role="alert"`) in the section until the next try.
- Review, page image from 44rem: the sticky column sits `--space-8` plus `--space-5` below the top, so the page buttons stay below the header. The image is at most `100svh` minus that offset, the approve bar (`--bar`), the page picker (`--control`) and two gaps of `--space-4`. The frame (`.sheet`) is exactly as large as the picture, with no empty edges, so the outline in percent lies on the picture.
- Review, under 44rem: the page image is at most 28svh high and does not stick, so the first piece's text starts in the first screen above the approve bar (at 740px on a 390 by 844 phone). A sticky image there would cover the text, because the bar and the top bar already take 190px.
- Tab titles: every page sets its own title through `PageStart` in `frontend/src/components/PageStart.tsx`, the one place that knows the site name. The landing page is "exam help"; the others are "Ask · exam help", "Documents · exam help", "Questions · exam help" and "Page not found · exam help". The review page shows the document's title in front of the site name once the document has loaded, and "exam help" before that. `PageStart` renders React's `<title>` element, which React puts in front of the fixed title of `frontend/index.html`, so the fixed one only shows until the app starts.
- Skip link: `PageStart` also renders "Skip to content" (`.skip-link`), the first thing the Tab key reaches on every page. It is clipped to one pixel until it has focus, then it shows as a small pill in the top left corner, over the brand. It jumps to the page's `main` element (the `Main` component in `frontend/src/components/PageStart.tsx`), which has the id `main` and `tabindex="-1"` so focus moves with the jump; `main` shows no focus ring, because it is not a control. A page that has no `AdminPage` around it places `<PageStart />` itself, before its bar.
- Documents, phone: when the table's wrapper is narrower than 40rem, `.table-cards` shows each row as a stacked block: the title link on its own line, then the date, the status and the piece count on one line, with a hairline between rows. The rule is a container query on the wrapper, so it follows the room the table has, not the screen. The head row is clipped to one pixel and stays in the page for screen readers. The piece count gets its word back from the cell's `data-label` ("Pieces 2"), because a bare number means nothing without its column head. At 390px wide nothing scrolls sideways. The questions table keeps the sideways scroll.
- Review, matches: the "91% similar" number sits at the right end of the match's title row (`.match-head`), in small soft tabular figures, and the match text follows under it. The number is outside the radio's label, so the name of the choice is still the title and the audience. Under 30rem of screen width the number takes its own line under the title, aligned to the end, so a long title keeps the full width of the card.
- Error messages: the alert icon in `.error` is 1em, the size of the message text.
- The tab icon is a three by three dot grid on ink with one red dot, the same idea as the red full stop of the brand.

### States

- Hover: the surface or border gets darker.
- Press: the control shrinks a little (`scale`).
- Keyboard focus: a 3px red ring on buttons, links and choices. A text field or dropdown gets a 2px ink ring instead, because a field shows its ring on every click and a red ring there reads as an error. The ring sits directly on the border and the border turns ink too, so it reads as one thick line; a gap between them looked like two rings. Red on a field always means "fix this".
- Entry: a new message fades in and rises 8px over `--dur-enter`. The start values are set with `@starting-style`, so no script is involved. A browser without `@starting-style` shows the message at once.
- Motion rule: every transition and every looping animation added from now on is written inside `@media (prefers-reduced-motion: no-preference)`. With "reduce motion" on, nothing moves: messages appear at once, the waiting dots are three still grey dots, and the caret does not blink.

## Contrast

Measured with the WCAG 2 formula. Text needs 4.5 to 1. Borders and the focus ring need 3 to 1.

| Pair | Where | Ratio |
|---|---|---|
| `--ink` on `--bg` | Body text, field focus ring, dropdown arrow on the page | 16.45 |
| `--ink` on `--card` | Text on cards, fields, dropdown arrow inside the field | 17.94 |
| `--ink` on `--line` | Segmented control, replaced badge, quiet button on hover | 12.73 |
| `--card` on `--ink` | Primary button, pending badge | 17.94 |
| `--card` on `--ink-hover` | Primary button on hover | 12.14 |
| `--soft` on `--bg` | Secondary text, placeholder, still waiting dots | 5.90 |
| `--soft` on `--card` | Labels, table head, notes, approved badge | 6.43 |
| `--red` on `--bg` | Error text, withdrawn badge, focus ring | 4.85 |
| `--red` on `--card` | Error text, withdrawn badge, focus ring | 5.29 |
| `--red` on `--line` | Focus ring on the segmented control | 3.75 |
| `--field` on `--bg` | Field and file drop border | 3.63 |
| `--field` on `--card` | Field border | 3.95 |

`--line` (1.29 on `--bg`) is decoration only. It never carries meaning and is never the only edge of a control that takes input.

## Limits

- A table scrolls sideways on a narrow screen unless its wrapper has `.table-cards`. Only the documents table has it. Stacked rows are laid out with `display: block` and `flex`; Chrome keeps the table roles for them, and other browsers were not checked.
- The styled list of a dropdown needs `appearance: base-select` (Chrome and Edge 135, Safari 27). Firefox shows its own list.
- The dropdown arrow sits on the right edge. A right-to-left layout would need it mirrored.
- `frontend/public/favicon.svg` cannot read the tokens, so it repeats the values of `--ink`, `--card` and `--red`. Change them there too if the tokens change. Red on ink is 3.39 to 1, enough for a graphic.
- `theme-color` in `frontend/index.html` is a copy of `--bg`, because a meta tag cannot read the tokens. Change it there too if `--bg` changes.
