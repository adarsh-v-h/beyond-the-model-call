import { describe, expect, it, vi } from "vitest";
import { ApiError, type AskEvent, ask, getOptions, reportAnswer } from "../src/api/client";
import { getSessionId } from "../src/storage";
import { OPTIONS, block, json, liveStream, stream } from "./helpers";

const PROFILE = { scheme: "2022", semester: "5", branch: "CS" };

describe("ask", () => {
  it("posts the question and reads events split across reads", async () => {
    const fetchMock = vi.fn(async () =>
      stream([
        'event: token\ndata: {"text":"Rs "}\n\nevent: tok',
        'en\ndata: {"text":"500"}\n\n',
        'event: done\r\ndata: {"answer_id":7,"answer":"Rs 500","sources":[],"path":"new"}\r\n\r\n',
      ]),
    );
    vi.stubGlobal("fetch", fetchMock);
    const events: AskEvent[] = [];
    await ask("What is the late fee?", PROFILE, (e) => events.push(e));
    expect(events).toEqual([
      { type: "token", text: "Rs " },
      { type: "token", text: "500" },
      { type: "done", answer_id: 7, answer: "Rs 500", sources: [], path: "new" },
    ]);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/ask");
    expect(init.method).toBe("POST");
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual({
      question: "What is the late fee?",
      scheme: "2022",
      semester: 5,
      branch: "CS",
    });
  });

  it("skips keep-alive comments", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => stream([": ping\n\n", block("token", { text: "Hi" })])));
    const events: AskEvent[] = [];
    await ask("q", PROFILE, (e) => events.push(e));
    expect(events).toEqual([{ type: "token", text: "Hi" }]);
  });

  it("keeps a character whole when its bytes are split across reads", async () => {
    const bytes = new TextEncoder().encode(block("token", { text: "\u20b9500" }));
    const cut = bytes.indexOf(0xe2) + 1;
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(bytes.slice(0, cut));
        c.enqueue(bytes.slice(cut));
        c.close();
      },
    });
    vi.stubGlobal("fetch", vi.fn(async () => new Response(body)));
    const events: AskEvent[] = [];
    await ask("q", PROFILE, (e) => events.push(e));
    expect(events).toEqual([{ type: "token", text: "\u20b9500" }]);
  });

  it("hands over each event before the stream ends", async () => {
    const live = liveStream();
    vi.stubGlobal("fetch", vi.fn(async () => live.response));
    const events: AskEvent[] = [];
    const finished = ask("q", PROFILE, (e) => events.push(e));
    live.send(block("token", { text: "Rs " }));
    await vi.waitFor(() => expect(events).toEqual([{ type: "token", text: "Rs " }]));
    live.close();
    await finished;
  });

  it("passes fallback events through", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        stream([
          'event: fallback\ndata: {"kind":"not_found","message":"Ask the exam section.","path":"fallback"}\n\n',
        ]),
      ),
    );
    const events: AskEvent[] = [];
    await ask("Who won the match?", PROFILE, (e) => events.push(e));
    expect(events).toEqual([
      { type: "fallback", kind: "not_found", message: "Ask the exam section.", path: "fallback" },
    ]);
  });

  it("rejects with the server's detail when the request fails", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ detail: "unknown branch" }, 422)));
    await expect(ask("q", PROFILE, () => {})).rejects.toThrow("unknown branch");
    vi.stubGlobal("fetch", vi.fn(async () => new Response("oops", { status: 500 })));
    await expect(ask("q", PROFILE, () => {})).rejects.toThrow("Request failed");
  });

  it("keeps the status and says whether the message is the server's", async () => {
    const failure = async (response: Response) => {
      vi.stubGlobal("fetch", vi.fn(async () => response));
      const error = await getOptions().catch((e: unknown) => e);
      expect(error).toBeInstanceOf(ApiError);
      const { message, status, fromServer } = error as ApiError;
      return { message, status, fromServer };
    };
    expect(await failure(json({ detail: "unknown branch" }, 422))).toEqual({
      message: "unknown branch",
      status: 422,
      fromServer: true,
    });
    expect(await failure(json({ detail: [{ loc: ["body", "question"], msg: "too long" }] }, 422))).toEqual(
      { message: "too long", status: 422, fromServer: true },
    );
    for (const response of [
      new Response("oops", { status: 500 }),
      json({ detail: "" }, 500),
      json({ detail: [] }, 500),
      json({}, 500),
    ]) {
      expect(await failure(response)).toEqual({
        message: "Request failed",
        status: 500,
        fromServer: false,
      });
    }
  });

  it("fails the same way for a question and a report", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ detail: "answer not found" }, 404)));
    for (const call of [ask("q", PROFILE, () => {}), reportAnswer(7)]) {
      const error = await call.catch((e: unknown) => e);
      expect(error).toBeInstanceOf(ApiError);
      expect(error).toMatchObject({ message: "answer not found", status: 404, fromServer: true });
    }
  });
});

describe("other calls", () => {
  it("gets the options", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(OPTIONS)));
    await expect(getOptions()).resolves.toEqual(OPTIONS);
  });

  it("keeps one session id and reports with it", async () => {
    const id = getSessionId();
    expect(id.length).toBeGreaterThanOrEqual(8);
    expect(getSessionId()).toBe(id);
    expect(localStorage.getItem("exam.session")).toBe(id);
    const fetchMock = vi.fn(async () => json({ reports: 2 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(reportAnswer(7)).resolves.toBe(2);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/answers/7/report");
    expect(init.method).toBe("POST");
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual({ session_id: id });
  });
});
