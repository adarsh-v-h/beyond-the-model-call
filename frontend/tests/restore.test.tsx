import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../src/App";
import { PENDING, approvedCopy, callsTo, held, routeFetch } from "./admin-helpers";
import { json } from "./helpers";

const DOCUMENT = "/api/admin/documents/9";
const BACK = "Back in review. Approve it again to use it.";
const NOT_REMOVED = "Could not remove it. Try again.";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>,
  );
}

function ready() {
  return { ...PENDING, pieces: PENDING.pieces.map((piece) => ({ ...piece, branch: "CS", matches: [] })) };
}

function withdrawn() {
  const pieces = approvedCopy().pieces.map((piece) => ({ ...piece, status: "withdrawn" }));
  return { ...approvedCopy(), status: "withdrawn", pieces };
}

function button(name: string | RegExp) {
  return screen.getByRole("button", { name }) as HTMLButtonElement;
}

describe("restoring a withdrawn document", () => {
  it("puts the document back in review and sends it once", async () => {
    const restoring = held(json({ pieces: 2 }));
    const fetchMock = routeFetch({
      [`GET ${DOCUMENT}`]: [json(withdrawn()), json(ready())],
      [`POST ${DOCUMENT}/restore`]: restoring.reply,
    });
    renderAt("/admin/documents/9");
    const restore = (await screen.findByRole("button", { name: "Restore" })) as HTMLButtonElement;
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(screen.queryByRole("button", { name: /withdraw/i })).toBeNull();
    await userEvent.click(restore);
    expect(restore.disabled).toBe(true);
    await userEvent.click(restore);
    restoring.release();
    await screen.findByRole("button", { name: "Approve" });
    expect(screen.getByRole("status").textContent).toBe(BACK);
    expect(screen.queryByRole("button", { name: "Restore" })).toBeNull();
    expect(callsTo(fetchMock, "POST", `${DOCUMENT}/restore`).length).toBe(1);
    const first = screen.getByRole("article", { name: "Piece 1" });
    expect(within(first).getByLabelText("Text")).toBeTruthy();
  });

  it.each([
    ["pending", ready()],
    ["approved", approvedCopy()],
  ])("is not offered for a document that is %s", async (_, document) => {
    routeFetch({ [`GET ${DOCUMENT}`]: json(document) });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    expect(screen.queryByRole("button", { name: "Restore" })).toBeNull();
  });

  it("shows why it was refused and can be tried again", async () => {
    routeFetch({
      [`GET ${DOCUMENT}`]: json(withdrawn()),
      [`POST ${DOCUMENT}/restore`]: json({ detail: "document has no pieces to restore" }, 409),
    });
    renderAt("/admin/documents/9");
    await userEvent.click(await screen.findByRole("button", { name: "Restore" }));
    expect((await screen.findByRole("alert")).textContent).toContain("document has no pieces to restore");
    expect(button("Restore").disabled).toBe(false);
    expect(screen.queryByText(BACK)).toBeNull();
  });

  it("is not offered twice when only the reload after it fails", async () => {
    routeFetch({
      [`GET ${DOCUMENT}`]: [json(withdrawn()), json({ detail: "down" }, 500)],
      [`POST ${DOCUMENT}/restore`]: json({ pieces: 2 }),
    });
    renderAt("/admin/documents/9");
    await userEvent.click(await screen.findByRole("button", { name: "Restore" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Could not load the new state. Reload the page.",
    );
    expect(screen.getByRole("status").textContent).toBe(BACK);
    expect(screen.queryByRole("button", { name: "Restore" })).toBeNull();
  });

  it("asks again for an action on a piece that is close to an approved one", async () => {
    const close = { ...PENDING, pieces: PENDING.pieces.map((piece) => ({ ...piece, branch: "CS" })) };
    routeFetch({
      [`GET ${DOCUMENT}`]: [json(withdrawn()), json(close)],
      [`POST ${DOCUMENT}/restore`]: json({ pieces: 2 }),
    });
    renderAt("/admin/documents/9");
    await userEvent.click(await screen.findByRole("button", { name: "Restore" }));
    const link = await screen.findByRole("link", { name: "1 piece to fix" });
    expect(button("Approve").disabled).toBe(true);
    expect(screen.getByRole("status").textContent).toBe(BACK);
    const second = screen.getByRole("article", { name: "Piece 2" });
    expect(within(second).getByText("Pick an action")).toBeTruthy();
    await userEvent.click(link);
    expect(document.activeElement).toBe(second);
  });

  it("starts the new review without the old choices and unsaved text", async () => {
    routeFetch({
      [`GET ${DOCUMENT}`]: [json(ready()), json(approvedCopy()), json(withdrawn()), json(ready())],
      [`POST ${DOCUMENT}/approve`]: json({ invalidated: [], blocked: [] }),
      [`POST ${DOCUMENT}/withdraw`]: json({ invalidated: [], blocked: [] }),
      [`POST ${DOCUMENT}/restore`]: json({ pieces: 2 }),
    });
    renderAt("/admin/documents/9");
    const before = await screen.findByRole("article", { name: "Piece 1" });
    await userEvent.type(within(before).getByLabelText("Text"), " Watches too.");
    await userEvent.click(within(before).getByRole("radio", { name: "Skip" }));
    await userEvent.click(button("Approve"));
    await userEvent.click(await screen.findByRole("button", { name: "Withdraw" }));
    await userEvent.click(button("Withdraw document"));
    await userEvent.click(await screen.findByRole("button", { name: "Restore" }));
    await screen.findByRole("button", { name: "Approve" });
    const after = screen.getByRole("article", { name: "Piece 1" });
    expect((within(after).getByRole("radio", { name: "Add" }) as HTMLInputElement).checked).toBe(true);
    expect((within(after).getByLabelText("Text") as HTMLTextAreaElement).value).toBe(
      "Phones are not allowed in the hall.",
    );
  });
});

const ROWS = ["Is there a dress code?", "Can I bring water?"].map((question_text, i) => ({
  id: i + 1,
  question_text,
  scheme: "2022",
  semester: "5",
  branch: "CS",
  asked_count: 4 - i,
  category: "Exam day",
}));

describe("finishing an unanswered question", () => {
  it("removes only that row, counts down and ends with none", async () => {
    const removing = held(new Response(null, { status: 204 }));
    const fetchMock = routeFetch({
      "GET /api/admin/answers?reported=true": json([]),
      "GET /api/admin/unanswered": json(ROWS),
      "DELETE /api/admin/unanswered/1": removing.reply,
      "DELETE /api/admin/unanswered/2": () => new Response(null, { status: 204 }),
    });
    renderAt("/admin/questions");
    const done = (await screen.findByRole("button", { name: "Done: Is there a dress code?" })) as HTMLButtonElement;
    expect(done.textContent).toContain("Done");
    await userEvent.click(done);
    expect(done.disabled).toBe(true);
    await userEvent.click(done);
    expect(screen.getByText("Is there a dress code?")).toBeTruthy();
    removing.release();
    await waitFor(() => expect(screen.queryByText("Is there a dress code?")).toBeNull());
    expect(callsTo(fetchMock, "DELETE", "/api/admin/unanswered/1").length).toBe(1);
    expect(screen.getByText("Can I bring water?")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: /^Unanswered\s*1$/ })).toBeTruthy();
    await userEvent.click(button("Done: Can I bring water?"));
    const heading = await screen.findByRole("heading", { level: 2, name: /^Unanswered\s*0$/ });
    expect(within(heading.closest("section")!).getByText("None.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps the row when it fails and clears the error as soon as it is tried again", async () => {
    const second = held(new Response(null, { status: 204 }));
    routeFetch({
      "GET /api/admin/answers?reported=true": json([]),
      "GET /api/admin/unanswered": json(ROWS),
      "DELETE /api/admin/unanswered/2": [
        json({ detail: "down" }, 500),
        second.reply,
      ],
    });
    renderAt("/admin/questions");
    await userEvent.click(await screen.findByRole("button", { name: "Done: Can I bring water?" }));
    const section = screen.getByRole("heading", { level: 2, name: /^Unanswered/ }).closest("section")!;
    expect((await within(section).findByRole("alert")).textContent).toBe(NOT_REMOVED);
    expect(screen.getByText("Can I bring water?")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: /^Unanswered\s*2$/ })).toBeTruthy();
    expect(button("Done: Can I bring water?").disabled).toBe(false);
    await userEvent.click(button("Done: Can I bring water?"));
    expect(screen.queryByText(NOT_REMOVED)).toBeNull();
    expect(screen.getByText("Can I bring water?")).toBeTruthy();
    second.release();
    await waitFor(() => expect(screen.queryByText("Can I bring water?")).toBeNull());
    expect(screen.queryByText(NOT_REMOVED)).toBeNull();
  });
});
