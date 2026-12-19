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

`src/storage.ts` is the only file that touches `localStorage`. It keeps scheme, semester and branch (`exam.scheme`, `exam.semester`, `exam.branch`) and the session id (`exam.session`), all under one `STORAGE_PREFIX = "exam."`. The chat page loads the profile on start and saves it on every change. A question is not sent until all three are picked. The first empty select gets focus and shows its error.

When the options arrive, a saved scheme, semester or branch that they do not offer is set to the empty string, on the page and in storage; the others stay. When the options cannot be loaded, the page shows "Could not load the choices. Reload the page." (`ChoicesError`) and keeps the saved profile, so a question can still be sent with it.

## API client

`src/api/client.ts` holds every request: `getOptions`, `ask` and `reportAnswer`, built on `request<T>(path, init?)` and `jsonInit(method, body)`, which the admin client will reuse. A response that is not ok becomes an `ApiError` with `message`, `status` and `fromServer`. The message is the `detail` when it is a non-empty string, or the `msg` of the first item when `detail` is a list. With neither, the message is "Request failed" and `fromServer` is false. When `fetch` itself fails (network down), that error passes on as it is.

A question refused with a status from 400 to 499 and a message from the server shows that message in the fallback box. Every other failure shows "Something went wrong. Please try again."

## How the stream is read

`ask` posts the question and reads the response body with a stream reader and one `TextDecoder` in streaming mode, so a character split across two reads stays whole. The text is cut into server-sent event blocks at each blank line. A block with no `data:` line (the keep-alive `: ping`) is skipped. Every other block becomes `{type: <event name>, ...<data JSON>}` and goes to `onEvent` as soon as the block is complete. Text after the last blank line waits for the next read.

The chat page shows `token` text as it arrives, with the red caret. `done` replaces the text with the final answer and adds the source line. `fallback` shows the fallback box. A failed request, or a stream that ends with neither, shows "Something went wrong. Please try again."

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
