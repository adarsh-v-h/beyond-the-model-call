# Frontend

The app is React, Vite and TypeScript in `frontend/`. The look comes from `docs/design-system.md`. Page layout that the design system has no class for is in `frontend/src/styles/pages.css`, with tokens only.

## Pages

| Route | File | What it is |
|---|---|---|
| `/` | `src/pages/Landing.tsx` | A two-column hero (text and the sample answer), two tiles, and a footer with the "Admin" link.. |
| `/demo` | `src/pages/Chat.tsx` | Profile selects, sample questions, the conversation and the question form. |
| `/admin` | `src/pages/admin/Documents.tsx` | Upload form with its own field checks (file, title, date, scheme and semester must all be given; scheme and semester start on "Pick"; a "Sample document" box, unticked, sends `is_sample` as "true" or "false"), and the table of uploaded documents, pending ones first. |
| `/admin/documents/:id` | `src/pages/admin/Review.tsx` | The scanned page beside one card per piece. Edit labels, pick an action, approve; withdraw an approved document after a confirm step; restore a withdrawn one. |
| `/admin/questions` | `src/pages/admin/Questions.tsx` | Two sections, each with its count in the heading: reported answers (edit, mark correct, hide) and the table of unanswered questions with their topic, each row with a Done button. A question that an approved document now answers shows "Answered by" and a link to that document under its text. A line above the table says what the list is for. |
| anything else | `src/pages/NotFound.tsx` | The shared nav, "Page not found" and a link home. |

Routes are set in `src/App.tsx`. The admin pages share the `Nav` with a Documents and a Questions link (`AdminPage` in `src/components/admin/shared.tsx`). Their extra styles are in `src/styles/admin.css`, with tokens only.

Shared pieces in `src/components/`: `Nav` (brand and the links a page gives it), `fields.tsx` (`Choice`, `FieldError` and `SelectField`, the one labelled select with an optional first option and error), `options.ts` (`useOptions`, which returns the options, whether they arrived and whether loading failed, plus the scheme and semester choice builders), `ChoicesError` (the one load error, shown once per page on the chat, Documents and Review), `ProfileFields` (the three selects, built on `SelectField`), `ProfileLine` (the folded profile and its "Change" button, shown after the first question), `Turn` (one question, its answer, the source line and the report button; a source from a sample document reads `Title (Sample), page 2`; a closing message gets the reaction, a thumbs-up emoji pill on the student's own bubble and no reply). Admin pieces are in `src/components/admin/`: `PieceCard` (one piece to review, with its draft changes and its action) and `AnswerCard` (one reported answer).

## Admin review rules

Unsaved edits and the chosen action of each piece live in the review page, so the Approve button can see them. A piece set to Skip never counts as a piece to fix. `needsFix` in `PieceCard.tsx` is the one rule for a piece to fix (a label not picked, an unsaved change, no action picked, or a Replace or Update without a target); the approve bar counts these pieces and links to the first. A piece with a match of 90% or more (`NEAR_IDENTICAL_PERCENT`, compared on the percentage the page shows) starts with no action picked (`startChoice`), and the start choice is worked out on each render, never stored, so a restored document asks again. The Save button of a piece shows only while it has an unsaved change, and after a save the focus moves to the piece. `takesTarget(action)` in `PieceCard.tsx` says that Replace and Update need a target. Approve or Withdraw is a call and then a reload. The notice shows as soon as the call works, and Approve, Withdraw, Withdraw document, Cancel and Restore stay disabled until the reload ends. Approve says "Approved." with the number of saved answers cleared (the different ids in `invalidated` and `blocked`). Pressing Withdraw clears the old notice. Restore (shown for a withdrawn document) clears the unsaved text and the chosen actions of the page and shows "Back in review. Approve it again to use it.". If only the reload fails, the old document stays with its notice and "Could not load the new state. Reload the page.", and those buttons are removed so the action cannot be sent twice. A refused call shows its message and leaves the buttons in place. The audience line of a read-only piece is left out when its scheme, semester or branch is empty.

## Profile

`src/storage.ts` is the only file that touches `localStorage`. It keeps scheme, semester and branch (`exam.scheme`, `exam.semester`, `exam.branch`) and the session id (`exam.session`), all under one `STORAGE_PREFIX = "exam."`. The chat page loads the profile on start and saves it on every change. A question is not sent until all three are picked. The first empty select gets focus and shows its error.

When the options arrive, a saved scheme, semester or branch that they do not offer is set to the empty string, on the page and in storage; the others stay. When the options cannot be loaded, the page shows "Could not load the choices. Reload the page." (`ChoicesError`) and keeps the saved profile, so a question can still be sent with it. The folded profile opens again whenever one of the three is missing.

## API client

`src/api/client.ts` holds every request: `getOptions`, `ask` and `reportAnswer`, built on `request<T>(path, init?)` and `jsonInit(method, body)`, which the admin client reuses. A response that is not ok becomes an `ApiError` with `message`, `status` and `fromServer`. The message is the `detail` when it is a non-empty string, or the `msg` of the first item when `detail` is a list. With neither, the message is "Request failed" and `fromServer` is false. When `fetch` itself fails (network down), that error passes on as it is.

A question refused with a status from 400 to 499 and a message from the server shows that message in the fallback box. Every other failure shows "Something went wrong. Try again."

`src/api/admin.ts` holds the admin requests, built on the same `request` and `jsonInit`, so the same error rule applies. It adds `listDocuments`, `uploadDocument` (form data), `getDocument`, `pageUrl`, `editPiece`, `approveDocument`, `withdrawDocument`, `restoreDocument`, `listUnanswered`, `removeUnanswered`, `listReported` and `editAnswer`. `request` returns `undefined` for a 204 reply, which has no body.

The Documents and Questions pages never show "Request failed"; they set their own texts. An upload failure is picked by `status` alone: 415 gives "Use a PDF, PNG or JPG.", anything else "Upload failed. Try again.". The lists give "Documents did not load. Reload the page." and "Could not load. Reload the page.". An answer card shows the message when `fromServer` is true and "Not saved. Try again." otherwise, which also covers a network failure.

## How the stream is read

`ask` posts the question and reads the response body with a stream reader and one `TextDecoder` in streaming mode, so a character split across two reads stays whole. The text is cut into server-sent event blocks at each blank line. A block with no `data:` line (the keep-alive `: ping`) is skipped. Every other block becomes `{type: <event name>, ...<data JSON>}` and goes to `onEvent` as soon as the block is complete. Text after the last blank line waits for the next read.

The backend sends an answer as one `token` with the whole text. The chat page shows `token` text with the red caret until `done` comes. `done` replaces the text with the final answer and adds the source line. `fallback` shows the fallback box, neutral unless its `kind` is `error`. A `fallback` of kind `closing` is the one exception: `applyEvent` turns it into the `reaction` answer, which shows no reply. `Turn` puts a `span.msg-reaction` with `role="img"` and `aria-label="Thumbs up"` as the last child of the student's bubble; its only content is the thumbs-up emoji (U+1F44D), drawn as a small round pill that hangs over the bubble's bottom inner corner, like a WhatsApp reaction. A failed request, or a stream that ends with neither, shows "Something went wrong. Try again." in the red form of the box.

`ask` in `src/api/client.ts` takes the previous reply as its last argument and sends it as `previous_reply` only when there is one. The chat page takes it from the turn just before: the answer text of a finished answer, or the message of a fixed reply whose event had `path` "fallback" (a `closing_unanswered` fallback shows its text like any other), cut to its last 4000 characters. The key is absent, never null, for the first question, after a turn that got the reaction and after an error. Fixed replies with `path` "clarify" (the greeting and "Ask a full question, for example: ...?") or "error" are never sent: the clarify replies end with an example question, so a "thanks" right after them would be read as an answer to that question and get no reaction. The backend needs it to tell "ok" as an answer to its own question from a closing, and to avoid a bare thumbs-up after a no-answer reply (see `docs/backend.md`, "Closing").

## Run the dev server

Start the backend on port 8000, then:

```
cd frontend && npm run dev
```

The page is at `http://127.0.0.1:5173`. Requests to `/api` go to the backend through the Vite proxy. The dev port comes from `FRONTEND_PORT` and the proxy target from `BACKEND_HOST` and `BACKEND_PORT` in the project's `.env`. Vite reads only variables with the prefixes `BACKEND_` and `FRONTEND_`, so no secret is loaded. Without a `.env` the defaults are 127.0.0.1, 8000 and 5173.

## Checks

```
cd frontend && npx tsc --noEmit && npx oxlint src && npx vitest run
cd frontend && npx vite build
```

The browser test (Playwright) walks the whole story with fake parts, so no model is called: `cd frontend && npx playwright test`. It needs Google Chrome and the test database, and starts its own two servers on ports 8100 and 5273. It never runs at the same time as pytest, because both use the test database, and it works only without `--headed`.
