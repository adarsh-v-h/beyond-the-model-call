# Frontend

The app is React, Vite and TypeScript in `frontend/`. The look comes from `docs/design-system.md`. Page layout that the design system has no class for is in `frontend/src/styles/pages.css`, with tokens only.

## Pages

| Route | File | What it is |
|---|---|---|
| `/` | `src/pages/Landing.tsx` | Hero, the three sample tiles, footer. Matches `mockup/landing.html`. |
| `/demo` | `src/pages/Chat.tsx` | Profile selects, sample questions, the conversation and the question form. |
| anything else | `src/pages/NotFound.tsx` | "Page not found" and a link home. No nav. |

Routes are set in `src/App.tsx`. The admin page comes later at `/admin`.

Shared pieces in `src/components/`: `Nav` (brand and the links a page gives it), `ProfileFields` (the three selects and their errors), `Turn` (one question, its answer, the source line and the report button).

## Profile

`src/profile.ts` keeps scheme, semester and branch in `localStorage` (`exam.scheme`, `exam.semester`, `exam.branch`). The chat page loads it on start and saves it on every change. A question is not sent until all three are picked. The first empty select gets focus and shows its error.

## API client

`src/api/client.ts` holds every request: `getOptions`, `ask`, `reportAnswer` and `getSessionId` (a random id kept in `localStorage["exam.session"]`). A response that is not ok becomes an `Error` with the `detail` of the JSON body, or "Request failed".

## How the stream is read

`ask` posts the question and reads the response body with a stream reader and one `TextDecoder` in streaming mode, so a character split across two reads stays whole. The text is cut into server-sent event blocks at each blank line. A block with no `data:` line (the keep-alive `: ping`) is skipped. Every other block becomes `{type: <event name>, ...<data JSON>}` and goes to `onEvent` as soon as the block is complete. Text after the last blank line waits for the next read.

The chat page shows `token` text as it arrives, with the red caret. `done` replaces the text with the final answer and adds the source line. `fallback` shows the fallback box. A failed request, or a stream that ends with neither, shows "Something went wrong. Please try again."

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
