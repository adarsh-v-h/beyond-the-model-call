import { getSessionId } from "../storage";

type Branch = { code: string; name: string };
export type Options = {
  schemes: string[];
  semesters: number[];
  branches: Branch[];
  categories: string[];
};
export type Source = {
  title: string;
  issued_on: string | null;
  page_no: number | null;
  sample?: boolean;
};
export type AskEvent =
  | { type: "token"; text: string }
  | { type: "done"; answer_id: number | null; answer: string; sources: Source[]; path: string }
  | { type: "fallback"; kind: string; message: string; path: string };
export type Profile = { scheme: string; semester: string; branch: string };

const NO_MESSAGE = "Request failed";

export class ApiError extends Error {
  status: number;
  fromServer: boolean;

  constructor(message: string, status: number, fromServer: boolean) {
    super(message);
    this.status = status;
    this.fromServer = fromServer;
  }
}

function detailMessage(detail: unknown): string | null {
  if (typeof detail === "string") return detail || null;
  if (Array.isArray(detail)) {
    const msg = detail[0]?.msg;
    return typeof msg === "string" && msg ? msg : null;
  }
  return null;
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(path, init);
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  const message = detailMessage(body?.detail);
  throw new ApiError(message ?? NO_MESSAGE, response.status, message !== null);
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init);
  return response.status === 204 ? (undefined as T) : response.json();
}

export function jsonInit(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export function getOptions(): Promise<Options> {
  return request("/api/options");
}

function parseBlock(block: string): AskEvent | null {
  let name = "message";
  const data: string[] = [];
  for (const line of block.split(/\r?\n/)) {
    if (line.startsWith("event:")) name = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  if (data.length === 0) return null;
  return { type: name, ...JSON.parse(data.join("\n")) } as AskEvent;
}

export async function ask(
  question: string,
  profile: Profile,
  onEvent: (event: AskEvent) => void,
  previousReply?: string,
): Promise<void> {
  const response = await send(
    "/api/ask",
    jsonInit("POST", {
      question,
      scheme: profile.scheme,
      semester: Number(profile.semester),
      branch: profile.branch,
      ...(previousReply ? { previous_reply: previousReply } : {}),
    }),
  );
  if (!response.body) throw new ApiError(NO_MESSAGE, response.status, false);

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = parseBlock(block);
      if (event) onEvent(event);
    }
  }
}

export async function reportAnswer(answerId: number): Promise<number> {
  const body = await request<{ reports: number }>(
    `/api/answers/${answerId}/report`,
    jsonInit("POST", { session_id: getSessionId() }),
  );
  return body.reports;
}
