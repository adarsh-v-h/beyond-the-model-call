import { vi } from "vitest";
import { OPTIONS, json } from "./helpers";

type Reply = Response | (() => Response | Promise<Response>);
type Routes = Record<string, Reply | Reply[]>;

export function routeFetch(routes: Routes) {
  const queues = new Map<string, Reply[]>(
    Object.entries(routes).map(([key, value]) => [key, Array.isArray(value) ? [...value] : [value]]),
  );
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${String(input)}`;
    if (key === "GET /api/options" && !queues.has(key)) return json(OPTIONS);
    const queue = queues.get(key);
    if (!queue || queue.length === 0) throw new Error(`unexpected fetch ${key}`);
    const reply = queue.length > 1 ? queue.shift()! : queue[0]!;
    return typeof reply === "function" ? reply() : reply.clone();
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function held(reply: Response) {
  let release!: () => void;
  const waiting = new Promise<Response>((resolve) => {
    release = () => resolve(reply);
  });
  return { reply: () => waiting, release };
}

export function callsTo(fetchMock: ReturnType<typeof routeFetch>, method: string, url: string) {
  return fetchMock.mock.calls.filter(
    ([input, init]) => String(input) === url && ((init as RequestInit | undefined)?.method ?? "GET") === method,
  );
}

export function jsonBody(call: unknown[] | undefined) {
  if (!call) throw new Error("no such call");
  return JSON.parse(String((call[1] as RequestInit).body));
}

export const PENDING = {
  id: 9,
  title: "Revised exam day rules",
  issued_on: "2026-12-01",
  status: "pending",
  pages: 2,
  blocks: [],
  pieces: [
    {
      id: 11,
      page_no: 1,
      block_id: null,
      text: "Phones are not allowed in the hall.",
      scheme: "2022",
      semester: "5",
      branch: "all",
      category: "Exam day",
      status: "pending",
      matches: [],
    },
    {
      id: 12,
      page_no: 2,
      block_id: null,
      text: "Late fee is Rs 500.",
      scheme: "2022",
      semester: "5",
      branch: null,
      category: "Registration and fees",
      status: "pending",
      matches: [
        {
          id: 5,
          document_title: "Fees circular",
          text: "Late fee is Rs 300.",
          scheme: "2022",
          semester: "all",
          branch: "all",
          similarity: 0.966,
        },
      ],
    },
  ],
};

export function approvedCopy() {
  return {
    ...PENDING,
    status: "approved",
    pieces: PENDING.pieces.map((piece) => ({ ...piece, branch: "CS", status: "approved" })),
  };
}
