# Frontend

The app is React, Vite and TypeScript in `frontend/`. The look comes from `docs/design-system.md`. Page layout that the design system has no class for is in `frontend/src/styles/pages.css`, with tokens only.

## Pages

| Route | File | What it is |
|---|---|---|
| `/` | `src/pages/Landing.tsx` | A two-column hero (text and the sample answer), two tiles, and a footer with the "Admin" link. Matches `mockup/landing.html`. |
| `/demo` | `src/pages/Chat.tsx` | Profile selects, sample questions, the conversation and the question form. |
| `/admin` | `src/pages/admin/Documents.tsx` | Upload form with its own field checks (file, title, date, scheme and semester must all be given; scheme and semester start on "Pick"), and the table of uploaded documents, pending ones first. |
| `/admin/documents/:id` | `src/pages/admin/Review.tsx` | The scanned page beside one card per piece. Edit labels, pick an action, approve; or withdraw an approved document after a confirm step. |
| `/admin/questions` | `src/pages/admin/Questions.tsx` | Two sections, each with its count in the heading: reported answers (edit, mark correct, hide) and the table of unanswered questions. |
| anything else | `src/pages/NotFound.tsx` | The shared nav, "Page not found" and a link home. |

Routes are set in `src/App.tsx`. The admin pages share the `Nav` with a Documents and a Questions link (`AdminPage` in `src/components/admin/shared.tsx`). Their extra styles are in `src/styles/admin.css`, with tokens only.

Shared pieces in `src/components/`: `Nav` (brand and the links a page gives it), `ProfileFields` (the three selects and their errors), `ProfileLine` (the folded profile and its "Change" button, shown after the first question), `Turn` (one question, its answer, the source line and the report button). Admin pieces are in `src/components/admin/`: `PieceCard` (one piece to review, with its draft changes and its action) and `AnswerCard` (one reported answer).

## Admin review rules

Unsaved edits and the chosen action of each piece live in the review page, so the Approve button can see them. A piece set to Skip never blocks Approve. After Approve or Withdraw the page reloads the document first and only then shows its notice.

## Profile

`src/profile.ts` keeps scheme, semester and branch in `localStorage` (`exam.scheme`, `exam.semester`, `exam.branch`). The chat page loads it on start and saves it on every change. A question is not sent until all three are picked. The first empty select gets focus and shows its error.

## API client

`src/api/client.ts` holds every request: `getOptions`, `ask`, `reportAnswer` and `getSessionId` (a random id kept in `localStorage["exam.session"]`). A response that is not ok becomes an `Error` with the `detail` of the JSON body, or "Request failed".

`src/api/admin.ts` holds the admin requests with the same error rule, and also reads the first message of a 422 list. A reply that is not ok becomes an `ApiError`: an `Error` with the same message as before, plus `status` and `fromServer` (true when the server sent a message, false for the "Request failed" fallback). It adds `listDocuments`, `uploadDocument` (form data), `getDocument`, `pageUrl`, `editPiece`, `approveDocument`, `withdrawDocument`, `listUnanswered`, `listReported` and `editAnswer`.

The Documents and Questions pages never show "Request failed"; they set their own texts. An upload failure is picked by `status` alone: 415 gives "Use a PDF, PNG or JPG.", anything else "Upload failed. Try again.". The lists give "Documents did not load. Reload the page." and "Could not load. Reload the page.". An answer card shows the message when `fromServer` is true and "Not saved. Try again." otherwise, which also covers a network failure.

## How the stream is read

`ask` posts the question and reads the response body with a stream reader and one `TextDecoder` in streaming mode, so a character split across two reads stays whole. The text is cut into server-sent event blocks at each blank line. A block with no `data:` line (the keep-alive `: ping`) is skipped. Every other block becomes `{type: <event name>, ...<data JSON>}` and goes to `onEvent` as soon as the block is complete. Text after the last blank line waits for the next read.

The chat page shows `token` text as it arrives, with the red caret. `done` replaces the text with the final answer and adds the source line. `fallback` shows the fallback box, neutral unless its `kind` is `error`. A failed request, or a stream that ends with neither, shows "Something went wrong. Try again." in the red form of the box.

## Run the dev server

Start the backend on port 8000, then:

```
cd frontend && npm run dev
```

The page is at `http://127.0.0.1:5173`. Requests to `/api` go to the backend through the Vite proxy.

## Checks

```
cd frontend && npx tsc --noEmit && npx oxlint src && npx vitest run
cd frontend && npx vite build
```
