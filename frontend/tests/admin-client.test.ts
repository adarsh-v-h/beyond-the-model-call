import { describe, expect, it } from "vitest";
import {
  approveDocument,
  blockImageUrl,
  editAnswer,
  editBlock,
  editPiece,
  listReported,
  pageUrl,
  uploadDocument,
  withdrawDocument,
} from "../src/api/admin";
import { callsTo, routeFetch } from "./admin-helpers";
import { json } from "./helpers";

describe("admin client", () => {
  it("uploads the file and its fields as form data", async () => {
    const fetchMock = routeFetch({ "POST /api/admin/documents": json({ id: 9, pieces: 4 }, 201) });
    const file = new File(["%PDF-1.7"], "rules.pdf", { type: "application/pdf" });
    await expect(
      uploadDocument({ file, title: "Rules", issued_on: "2026-12-01", scheme: "2022", semester: "all" }),
    ).resolves.toEqual({ id: 9, pieces: 4 });
    const init = callsTo(fetchMock, "POST", "/api/admin/documents")[0]?.[1] as RequestInit;
    expect(init.body).toBeInstanceOf(FormData);
    const form = init.body as FormData;
    expect((form.get("file") as File).name).toBe("rules.pdf");
    expect([form.get("title"), form.get("issued_on"), form.get("scheme"), form.get("semester")]).toEqual([
      "Rules",
      "2026-12-01",
      "2022",
      "all",
    ]);
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });

  it("sends only the given piece fields and the approve actions", async () => {
    const fetchMock = routeFetch({
      "PATCH /api/admin/chunks/12": json({ id: 12 }),
      "POST /api/admin/documents/9/approve": json({ invalidated: [3], blocked: [] }),
      "POST /api/admin/documents/9/withdraw": json({ invalidated: [], blocked: [] }),
    });
    await editPiece(12, { branch: "CS" });
    const patch = callsTo(fetchMock, "PATCH", "/api/admin/chunks/12")[0]?.[1] as RequestInit;
    expect(JSON.parse(String(patch.body))).toEqual({ branch: "CS" });
    expect(new Headers(patch.headers).get("Content-Type")).toBe("application/json");
    const actions = [
      { chunk_id: 11, action: "add" as const },
      { chunk_id: 12, action: "replace" as const, target_id: 5 },
    ];
    await expect(approveDocument(9, actions)).resolves.toEqual({ invalidated: [3], blocked: [] });
    const post = callsTo(fetchMock, "POST", "/api/admin/documents/9/approve")[0]?.[1] as RequestInit;
    expect(JSON.parse(String(post.body))).toEqual({ actions });
    await withdrawDocument(9);
    expect(callsTo(fetchMock, "POST", "/api/admin/documents/9/withdraw").length).toBe(1);
  });

  it("reads the error detail, including FastAPI's list form", async () => {
    routeFetch({
      "PATCH /api/admin/chunks/12": json({ detail: "only pending pieces can be edited" }, 409),
      "PATCH /api/admin/answers/21": json(
        { detail: [{ type: "value_error", loc: ["body", "answer_text"], msg: "too long" }] },
        422,
      ),
      "GET /api/admin/answers?reported=true": new Response("oops", { status: 500 }),
    });
    await expect(editPiece(12, { text: "x" })).rejects.toThrow("only pending pieces can be edited");
    await expect(editAnswer(21, { answer_text: "x" })).rejects.toThrow("too long");
    await expect(listReported()).rejects.toThrow("Request failed");
  });

  it("sends the edits of a table in one call and returns its reply", async () => {
    const reply = { block: { id: 21 }, pieces: [{ id: 32 }] };
    const fetchMock = routeFetch({ "PATCH /api/admin/blocks/21": json(reply) });
    const edits = [
      { row: 1, column: 0, split: true as const },
      { row: 2, column: 0, text: "12-01-2027" },
      { row: 3, column: 0, checked: true as const },
    ];
    await expect(editBlock(21, edits)).resolves.toEqual(reply);
    const patch = callsTo(fetchMock, "PATCH", "/api/admin/blocks/21")[0]?.[1] as RequestInit;
    expect(JSON.parse(String(patch.body))).toEqual({ edits });
    expect(new Headers(patch.headers).get("Content-Type")).toBe("application/json");
  });

  it("builds the image paths", () => {
    expect(pageUrl(9, 2)).toBe("/api/admin/documents/9/pages/2");
    expect(blockImageUrl(21)).toBe("/api/admin/blocks/21/image");
  });
});
