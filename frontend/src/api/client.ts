export type Branch = { code: string; name: string };
export type Options = {
  schemes: string[];
  semesters: number[];
  branches: Branch[];
  categories: string[];
};
export type Source = { title: string; issued_on: string | null; page_no: number | null };
export type AskEvent =
  | { type: "token"; text: string }
  | { type: "done"; answer_id: number | null; answer: string; sources: Source[]; path: string }
  | { type: "fallback"; kind: string; message: string; path: string };
export type Profile = { scheme: string; semester: string; branch: string };

const JSON_HEADERS = { "Content-Type": "application/json" };

async function failure(response: Response): Promise<Error> {
  const body = await response.json().catch(() => null);
  const detail = body?.detail;
  return new Error(typeof detail === "string" && detail ? detail : "Request failed");
}

export async function getOptions(): Promise<Options> {
  const response = await fetch("/api/options");
  if (!response.ok) throw await failure(response);
  return response.json();
}

export function getSessionId(): string {
  let id = localStorage.getItem("exam.session");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("exam.session", id);
  }
  return id;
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
): Promise<void> {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({
      question,
      scheme: profile.scheme,
      semester: Number(profile.semester),
      branch: profile.branch,
    }),
  });
  if (!response.ok) throw await failure(response);
  if (!response.body) throw new Error("Request failed");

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
  const response = await fetch(`/api/answers/${answerId}/report`, {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ session_id: getSessionId() }),
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()).reports;
}
