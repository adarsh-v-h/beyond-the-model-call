import { vi } from "vitest";

export const OPTIONS = {
  schemes: ["2021", "2022", "2025"],
  semesters: [1, 2, 3, 4, 5, 6, 7, 8],
  branches: [
    { code: "CS", name: "Computer Science and Engineering" },
    { code: "EC", name: "Electronics and Communication Engineering" },
  ],
  categories: ["Exam day", "Registration and fees", "Results"],
};

export function sseBody(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

export function liveStream() {
  const encoder = new TextEncoder();
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c;
    },
  });
  return {
    response: new Response(body, { headers: { "Content-Type": "text/event-stream" } }),
    send: (text: string) => controller.enqueue(encoder.encode(text)),
    close: () => controller.close(),
  };
}

export function block(name: string, data: unknown): string {
  return `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
}

export function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function stream(chunks: string[]): Response {
  return new Response(sseBody(chunks), { headers: { "Content-Type": "text/event-stream" } });
}

export type Route = (url: string, init?: RequestInit) => Response | Promise<Response>;

export function mockFetch(askResponses: Array<() => Response>, extra?: Route) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url === "/api/options") return json(OPTIONS);
    if (url === "/api/ask") {
      const next = askResponses.shift();
      if (!next) throw new Error("unexpected ask");
      return next();
    }
    if (extra) return extra(url, init);
    throw new Error(`unexpected fetch ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function askCalls(fetchMock: ReturnType<typeof mockFetch>) {
  return fetchMock.mock.calls.filter(([url]) => String(url) === "/api/ask");
}
