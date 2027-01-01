import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../src/App";
import { PENDING, approvedCopy, callsTo, held, jsonBody, routeFetch } from "./admin-helpers";
import { json } from "./helpers";

const NO_CHOICES = "Could not load the choices. Reload the page.";
const NO_RELOAD = "Could not load the new state. Reload the page.";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>,
  );
}

const DOCUMENTS = [
  {
    id: 9,
    title: "Revised exam day rules",
    issued_on: "2026-12-01",
    uploaded_at: "2026-12-18T04:00:00+00:00",
    status: "pending",
    pieces: 2,
    to_check: 4,
  },
  {
    id: 4,
    title: "Fees circular",
    issued_on: "2026-11-02",
    uploaded_at: "2026-12-17T04:00:00+00:00",
    status: "approved",
    pieces: 6,
    to_check: 0,
  },
];

function piece(n: number) {
  return screen.getByRole("article", { name: `Piece ${n}` });
}

function shownPage() {
  return screen.getByRole("img", { name: /^Page \d of Revised exam day rules$/ });
}

describe("documents view", () => {
  it("lists the documents with links and status words, pending first", async () => {
    const more = [
      { ...DOCUMENTS[1]!, id: 5, title: "Hall rules" },
      { ...DOCUMENTS[0]!, id: 11, title: "Late fee notice" },
    ];
    routeFetch({ "GET /api/admin/documents": json([DOCUMENTS[1], DOCUMENTS[0], more[0], more[1]]) });
    renderAt("/admin");
    expect(screen.getByRole("heading", { level: 1, name: "Documents" })).toBeTruthy();
    const table = await screen.findByRole("region", { name: "Uploaded documents" });
    const link = within(table).getByRole("link", { name: "Revised exam day rules" });
    expect(link.getAttribute("href")).toBe("/admin/documents/9");
    const rows = within(table).getAllByRole("row");
    expect(rows.slice(1).map((row) => within(row).getByRole("link").textContent)).toEqual([
      "Revised exam day rules",
      "Late fee notice",
      "Fees circular",
      "Hall rules",
    ]);
    expect(within(rows[1]!).getByText("Pending")).toBeTruthy();
    expect(within(rows[1]!).getByText("2")).toBeTruthy();
    expect(within(rows[3]!).getByText("Approved")).toBeTruthy();
    expect(within(rows[3]!).getByText("2 Nov 2026")).toBeTruthy();
    const nav = screen.getByRole("link", { name: "Documents" });
    expect(nav.getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Questions" }).getAttribute("aria-current")).toBeNull();
  });

  it("says how many cells of each document need a look", async () => {
    const one = { ...DOCUMENTS[0]!, id: 11, title: "Late fee notice", to_check: 1 };
    routeFetch({ "GET /api/admin/documents": json([DOCUMENTS[0], DOCUMENTS[1], one]) });
    renderAt("/admin");
    const table = await screen.findByRole("region", { name: "Uploaded documents" });
    const heads = within(table).getAllByRole("columnheader");
    expect(heads[heads.length - 1]!.textContent).toBe("To check");
    const last = (title: string) => {
      const row = within(table).getByRole("link", { name: title }).closest("tr")!;
      return row.cells[row.cells.length - 1]!;
    };
    const many = last("Revised exam day rules");
    expect(many.textContent).toBe("4 cells");
    expect(many.querySelector("svg")).toBeTruthy();
    expect(many.getAttribute("data-label")).toBe("To check");
    expect(last("Late fee notice").textContent).toBe("1 cell");
    const none = last("Fees circular");
    expect(none.textContent).toBe("None");
    expect(none.querySelector("svg")).toBeNull();
    expect(none.getAttribute("data-label")).toBe("To check");
  });

  it("says so when the scheme and semester choices cannot be loaded", async () => {
    routeFetch({
      "GET /api/options": json({ detail: "down" }, 500),
      "GET /api/admin/documents": json([]),
    });
    renderAt("/admin");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe(NO_CHOICES);
    expect(alert.classList.contains("error")).toBe(true);
    expect(alert.querySelector("svg")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Documents" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Upload" })).toBeTruthy();
    expect(await screen.findByText("No documents.")).toBeTruthy();
  });

  it("says when there are no documents", async () => {
    routeFetch({ "GET /api/admin/documents": json([]) });
    renderAt("/admin");
    await screen.findByText("No documents.");
    expect(screen.queryByRole("region", { name: "Uploaded documents" })).toBeNull();
    expect(screen.queryByText(NO_CHOICES)).toBeNull();
  });

  it("says when the list did not load", async () => {
    routeFetch({ "GET /api/admin/documents": json({ detail: "boom" }, 500) });
    renderAt("/admin");
    expect((await screen.findByRole("alert")).textContent).toBe(
      "Documents did not load. Reload the page.",
    );
  });

  it("points to the first missing field instead of uploading", async () => {
    const fetchMock = routeFetch({ "GET /api/admin/documents": json([]) });
    renderAt("/admin");
    await screen.findByText("No documents.");
    for (const name of ["Scheme", "Semester"]) {
      const choice = screen.getByLabelText(name) as HTMLSelectElement;
      expect(choice.value).toBe("");
      expect(choice.options[0]!.textContent).toBe("Pick");
    }
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    const file = screen.getByLabelText("File");
    expect(document.activeElement).toBe(file);
    expect(file.getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("Pick a file")).toBeTruthy();

    await userEvent.upload(file, new File(["%PDF"], "rules.pdf", { type: "application/pdf" }));
    expect(screen.getByText("rules.pdf")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Title"));
    expect(screen.getByLabelText("Title").getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("Enter a title")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Title"), "Rules");
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Issued on"));
    expect(screen.getByText("Pick a date")).toBeTruthy();
    expect(screen.getByLabelText("Issued on").getAttribute("aria-invalid")).toBe("true");
    fireEvent.change(screen.getByLabelText("Issued on"), { target: { value: "2026-12-01" } });
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Scheme"));
    expect(screen.getByLabelText("Scheme").getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("Pick a scheme")).toBeTruthy();
    await userEvent.selectOptions(screen.getByLabelText("Scheme"), "all");
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Semester"));
    expect(screen.getByText("Pick a semester")).toBeTruthy();
    expect(screen.getByLabelText("Semester").getAttribute("aria-invalid")).toBe("true");
    expect(callsTo(fetchMock, "POST", "/api/admin/documents").length).toBe(0);
  });

  it("uploads and opens the review", async () => {
    const fetchMock = routeFetch({
      "GET /api/admin/documents": json([]),
      "POST /api/admin/documents": json({ id: 9, pieces: 2 }, 201),
      "GET /api/admin/documents/9": json(PENDING),
    });
    renderAt("/admin");
    await screen.findByText("No documents.");
    await userEvent.upload(
      screen.getByLabelText("File"),
      new File(["%PDF"], "rules.pdf", { type: "application/pdf" }),
    );
    await userEvent.type(screen.getByLabelText("Title"), "Revised exam day rules");
    fireEvent.change(screen.getByLabelText("Issued on"), { target: { value: "2026-12-01" } });
    await userEvent.selectOptions(screen.getByLabelText("Scheme"), "2022");
    await userEvent.selectOptions(screen.getByLabelText("Semester"), "all");
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    const form = callsTo(fetchMock, "POST", "/api/admin/documents")[0]?.[1]?.body as FormData;
    expect([form.get("title"), form.get("issued_on"), form.get("scheme"), form.get("semester")]).toEqual([
      "Revised exam day rules",
      "2026-12-01",
      "2022",
      "all",
    ]);
  });

  it("shows why an upload failed and lets the admin try again", async () => {
    let fail!: () => void;
    const failed = new Promise<Response>((resolve) => {
      fail = () => resolve(new Response("", { status: 415 }));
    });
    const fetchMock = routeFetch({ "GET /api/admin/documents": json([]) });
    const listOnly = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) =>
      init?.method === "POST" ? failed : listOnly(input, init),
    );
    renderAt("/admin");
    await screen.findByText("No documents.");
    await userEvent.upload(
      screen.getByLabelText("File"),
      new File(["x"], "notes.png", { type: "image/png" }),
    );
    await userEvent.type(screen.getByLabelText("Title"), "Notes");
    fireEvent.change(screen.getByLabelText("Issued on"), { target: { value: "2026-12-01" } });
    await userEvent.selectOptions(screen.getByLabelText("Scheme"), "2022");
    await userEvent.selectOptions(screen.getByLabelText("Semester"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    const busy = await screen.findByRole("button", { name: "Reading" });
    expect(busy.textContent).toBe("Reading");
    expect((busy as HTMLButtonElement).disabled).toBe(true);
    fail();
    expect((await screen.findByRole("alert")).textContent).toBe("Use a PDF, PNG or JPG.");
    const button = screen.getByRole("button", { name: "Upload" }) as HTMLButtonElement;
    expect(button.disabled).toBe(false);
  });

  it.each([
    json({ detail: [{ msg: "Field required" }] }, 422),
    json({ detail: "unsupported file" }, 400),
    json({ detail: "boom" }, 500),
  ])("gives a plain text for any other upload failure (%#)", async (reply) => {
    routeFetch({
      "GET /api/admin/documents": json([]),
      "POST /api/admin/documents": reply,
    });
    renderAt("/admin");
    await screen.findByText("No documents.");
    expect(screen.getByText("Drop a PDF or scan, or click to pick")).toBeTruthy();
    await userEvent.upload(
      screen.getByLabelText("File"),
      new File(["%PDF"], "rules.pdf", { type: "application/pdf" }),
    );
    expect(screen.queryByText("Drop a PDF or scan, or click to pick")).toBeNull();
    expect(screen.getByText("Replace")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Title"), "Rules");
    fireEvent.change(screen.getByLabelText("Issued on"), { target: { value: "2026-12-01" } });
    await userEvent.selectOptions(screen.getByLabelText("Scheme"), "2022");
    await userEvent.selectOptions(screen.getByLabelText("Semester"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Upload failed. Try again.");
  });
});

describe("review view", () => {
  it("starts at the first piece's page", async () => {
    const later = { ...PENDING, pieces: [PENDING.pieces[1]!, PENDING.pieces[0]!] };
    routeFetch({ "GET /api/admin/documents/9": json(later) });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    expect(shownPage().getAttribute("src")).toBe("/api/admin/documents/9/pages/2");
  });

  it("shows the page beside the pieces and follows the chosen piece", async () => {
    routeFetch({ "GET /api/admin/documents/9": json(PENDING) });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    expect(screen.getByText("Issued 1 Dec 2026")).toBeTruthy();
    expect(shownPage().getAttribute("src")).toBe("/api/admin/documents/9/pages/1");
    expect(shownPage().getAttribute("alt")).toBe("Page 1 of Revised exam day rules");
    const pages = screen.getByRole("group", { name: "Page" });
    expect(within(pages).getAllByRole("radio").length).toBe(2);
    expect((within(pages).getByRole("radio", { name: "1" }) as HTMLInputElement).checked).toBe(true);
    await userEvent.click(within(piece(2)).getByLabelText("Text"));
    expect(shownPage().getAttribute("src")).toBe("/api/admin/documents/9/pages/2");
    await userEvent.click(within(pages).getByRole("radio", { name: "1" }));
    expect(shownPage().getAttribute("src")).toBe("/api/admin/documents/9/pages/1");
  });

  it("marks a missing branch, saves the fix and then allows approval", async () => {
    const fixed = { ...PENDING.pieces[1]!, branch: "CS" };
    const fetchMock = routeFetch({
      "GET /api/admin/documents/9": json(PENDING),
      "PATCH /api/admin/chunks/12": json(fixed),
    });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    const branch = within(piece(2)).getByLabelText("Branch") as HTMLSelectElement;
    expect(branch.value).toBe("");
    expect(branch.getAttribute("aria-invalid")).toBe("true");
    expect(within(piece(2)).getByText("Pick a branch")).toBeTruthy();
    expect((within(piece(1)).getByLabelText("Branch") as HTMLSelectElement).value).toBe("all");
    const approve = screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement;
    expect(approve.disabled).toBe(true);
    expect(screen.getByRole("link", { name: "1 piece to fix" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();

    await userEvent.click(within(piece(2)).getByRole("radio", { name: "Add" }));
    await userEvent.selectOptions(branch, "CS");
    expect(within(piece(2)).getByText("Not saved")).toBeTruthy();
    expect(approve.disabled).toBe(true);
    await userEvent.click(within(piece(2)).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(within(piece(2)).queryByText("Not saved")).toBeNull());
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
    expect(jsonBody(callsTo(fetchMock, "PATCH", "/api/admin/chunks/12")[0])).toEqual({ branch: "CS" });
    expect(within(piece(2)).queryByText("Pick a branch")).toBeNull();
    expect(approve.disabled).toBe(false);
    expect(screen.queryByRole("link", { name: /to fix$/ })).toBeNull();
  });

  it("sends one action per piece, with the chosen target, and reports the result", async () => {
    const ready = {
      ...PENDING,
      pieces: [PENDING.pieces[0]!, { ...PENDING.pieces[1]!, branch: "all" }],
    };
    const fetchMock = routeFetch({
      "GET /api/admin/documents/9": [json(ready), json(approvedCopy())],
      "POST /api/admin/documents/9/approve": json({ invalidated: [3], blocked: [3, 4] }),
    });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    expect((within(piece(1)).getByRole("radio", { name: "Replace" }) as HTMLInputElement).disabled).toBe(true);
    expect((within(piece(1)).getByRole("radio", { name: "Update" }) as HTMLInputElement).disabled).toBe(true);
    expect((within(piece(1)).getByRole("radio", { name: "Add" }) as HTMLInputElement).checked).toBe(true);
    const second = piece(2);
    expect(within(second).getByText("97% similar")).toBeTruthy();
    expect(within(second).getByText("Scheme 2022, all semesters, all branches")).toBeTruthy();
    await userEvent.click(within(second).getByRole("radio", { name: "Replace" }));
    const target = within(second).getByRole("radio", { name: /Fees circular/ }) as HTMLInputElement;
    expect(target.checked).toBe(true);
    expect(within(second).getByText("The chosen piece stops answering for this audience.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    await screen.findByText("Approved. 2 saved answers cleared.");
    await screen.findByRole("button", { name: "Withdraw" });
    expect(jsonBody(callsTo(fetchMock, "POST", "/api/admin/documents/9/approve")[0])).toEqual({
      actions: [
        { chunk_id: 11, action: "add" },
        { chunk_id: 12, action: "replace", target_id: 5 },
      ],
    });
    expect(callsTo(fetchMock, "GET", "/api/admin/documents/9").length).toBe(2);
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
  });

  it("blocks approval on unsaved text but never on a skipped piece", async () => {
    const fetchMock = routeFetch({
      "GET /api/admin/documents/9": [json(PENDING), json(approvedCopy())],
      "POST /api/admin/documents/9/approve": json({ invalidated: [], blocked: [] }),
    });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    const approve = screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement;
    await userEvent.click(within(piece(2)).getByRole("radio", { name: "Skip" }));
    expect(within(piece(2)).getByText("This piece is not used.")).toBeTruthy();
    expect(approve.disabled).toBe(false);
    await userEvent.type(within(piece(1)).getByLabelText("Text"), " Watches too.");
    expect(approve.disabled).toBe(true);
    expect(screen.getByRole("link", { name: "1 piece to fix" })).toBeTruthy();
    await userEvent.click(within(piece(1)).getByRole("radio", { name: "Skip" }));
    expect(approve.disabled).toBe(false);
    await userEvent.click(approve);
    await screen.findByText("Approved.");
    expect(jsonBody(callsTo(fetchMock, "POST", "/api/admin/documents/9/approve")[0])).toEqual({
      actions: [
        { chunk_id: 11, action: "skip" },
        { chunk_id: 12, action: "skip" },
      ],
    });
  });

  it("keeps the good news when only the reload after it fails", async () => {
    const ready = { ...PENDING, pieces: [PENDING.pieces[0]!] };
    const fetchMock = routeFetch({
      "GET /api/admin/documents/9": [json(ready), json({ detail: "down" }, 500)],
      "POST /api/admin/documents/9/approve": json({ invalidated: [3], blocked: [] }),
    });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect((await screen.findByRole("alert")).textContent).toContain(NO_RELOAD);
    expect(screen.getByRole("status").textContent).toMatch(/^Approved\./);
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(callsTo(fetchMock, "POST", "/api/admin/documents/9/approve").length).toBe(1);
  });

  it("offers no second withdrawal when the reload after it fails", async () => {
    routeFetch({
      "GET /api/admin/documents/9": [json(approvedCopy()), json({ detail: "down" }, 500)],
      "POST /api/admin/documents/9/withdraw": json({ invalidated: [], blocked: [] }),
    });
    renderAt("/admin/documents/9");
    await userEvent.click(await screen.findByRole("button", { name: "Withdraw" }));
    await userEvent.click(screen.getByRole("button", { name: "Withdraw document" }));
    expect((await screen.findByRole("alert")).textContent).toContain(NO_RELOAD);
    expect(screen.getByRole("status").textContent).toMatch(/^Withdrawn\./);
    expect(screen.queryByRole("button", { name: /withdraw/i })).toBeNull();
  });

  it("sends an approval once and shows the result before the page is loaded again", async () => {
    const ready = { ...PENDING, pieces: [PENDING.pieces[0]!] };
    const approval = held(json({ invalidated: [3], blocked: [] }));
    const reload = held(json(approvedCopy()));
    const fetchMock = routeFetch({
      "GET /api/admin/documents/9": [json(ready), reload.reply],
      "POST /api/admin/documents/9/approve": approval.reply,
    });
    renderAt("/admin/documents/9");
    const approve = (await screen.findByRole("button", { name: "Approve" })) as HTMLButtonElement;
    await userEvent.click(approve);
    expect(approve.disabled).toBe(true);
    await userEvent.click(approve);
    approval.release();
    expect((await screen.findByRole("status")).textContent).toMatch(/^Approved\./);
    expect(screen.queryByRole("alert")).toBeNull();
    reload.release();
    await screen.findByRole("button", { name: "Withdraw" });
    expect(callsTo(fetchMock, "POST", "/api/admin/documents/9/approve").length).toBe(1);
  });

  it("says so when the label choices cannot be loaded", async () => {
    routeFetch({
      "GET /api/options": json({ detail: "down" }, 500),
      "GET /api/admin/documents/9": json(PENDING),
    });
    renderAt("/admin/documents/9");
    expect(await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" })).toBeTruthy();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe(NO_CHOICES);
    expect(alert.querySelector("svg")).toBeTruthy();
    expect(piece(1)).toBeTruthy();
  });

  it.each(["scheme", "semester", "branch"])("leaves out the audience of a skipped piece with no %s", async (label) => {
    const skipped = { ...PENDING.pieces[0]!, [label]: null, status: "withdrawn" };
    routeFetch({
      "GET /api/admin/documents/9": json({ ...PENDING, status: "approved", pieces: [skipped] }),
    });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    expect(within(piece(1)).getByText("Phones are not allowed in the hall.")).toBeTruthy();
    expect(within(piece(1)).getByText("Exam day")).toBeTruthy();
    expect(piece(1).textContent).not.toMatch(/scheme/i);
  });

  it("shows why an approval was refused", async () => {
    const ready = { ...PENDING, pieces: [PENDING.pieces[0]!] };
    routeFetch({
      "GET /api/admin/documents/9": json(ready),
      "POST /api/admin/documents/9/approve": json({ detail: "document is not pending" }, 409),
    });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect((await screen.findByRole("alert")).textContent).toContain("document is not pending");
    expect((screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("asks before withdrawing an approved document", async () => {
    const fetchMock = routeFetch({
      "GET /api/admin/documents/9": [json(approvedCopy()), json({ ...approvedCopy(), status: "withdrawn" })],
      "POST /api/admin/documents/9/withdraw": json({ invalidated: [], blocked: [] }),
    });
    renderAt("/admin/documents/9");
    await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
    expect(within(piece(1)).queryByLabelText("Text")).toBeNull();
    expect(within(piece(1)).getByText("Phones are not allowed in the hall.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Withdraw" }));
    expect(screen.getByText("Students will stop getting answers from this document.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText("Students will stop getting answers from this document.")).toBeNull();
    expect(callsTo(fetchMock, "POST", "/api/admin/documents/9/withdraw").length).toBe(0);
    await userEvent.click(screen.getByRole("button", { name: "Withdraw" }));
    await userEvent.click(screen.getByRole("button", { name: "Withdraw document" }));
    await screen.findByText("Withdrawn.");
    expect(callsTo(fetchMock, "POST", "/api/admin/documents/9/withdraw").length).toBe(1);
    await waitFor(() => expect(screen.queryByRole("button", { name: "Withdraw" })).toBeNull());
  });

  it("says when the document does not exist", async () => {
    routeFetch({ "GET /api/admin/documents/77": json({ detail: "document not found" }, 404) });
    renderAt("/admin/documents/77");
    expect((await screen.findByRole("alert")).textContent).toContain("document not found");
  });
});

const REPORTED = [
  {
    id: 21,
    question_text: "tumtum grace marks rules",
    answer_text: "Up to 5 marks.",
    scheme: "2022",
    semester: "5",
    branch: "all",
    reports: 3,
    is_valid: false,
    is_manual: false,
  },
  {
    id: 22,
    question_text: "slithy scribe request",
    answer_text: "Apply a week before.",
    scheme: "all",
    semester: "all",
    branch: "all",
    reports: 1,
    is_valid: true,
    is_manual: false,
  },
];

const UNANSWERED = [
  {
    id: 1,
    question_text: "Is there a dress code?",
    scheme: "2022",
    semester: "5",
    branch: "CS",
    asked_count: 4,
    category: "Exam day",
  },
  {
    id: 2,
    question_text: "Can I write the exam in Hindi?",
    scheme: "2022",
    semester: "5",
    branch: "CS",
    asked_count: 1,
    category: null,
  },
];

describe("questions view", () => {
  it("lists reported answers and unanswered questions", async () => {
    routeFetch({
      "GET /api/admin/answers?reported=true": json(REPORTED),
      "GET /api/admin/unanswered": json(UNANSWERED),
    });
    renderAt("/admin/questions");
    expect(screen.getByRole("heading", { level: 1, name: "Questions" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Questions" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Documents" }).getAttribute("aria-current")).toBeNull();
    const hidden = await screen.findByRole("article", { name: "tumtum grace marks rules" });
    expect(screen.getByRole("heading", { level: 2, name: /^Reported answers\s*2$/ })).toBeTruthy();
    expect(within(hidden).getByText("3 reports")).toBeTruthy();
    expect(within(hidden).getByText("Hidden")).toBeTruthy();
    expect(within(hidden).getByText("2022 · Sem 5 · All branches")).toBeTruthy();
    expect(within(hidden).queryByRole("button", { name: "Hide" })).toBeNull();
    const shown = screen.getByRole("article", { name: "slithy scribe request" });
    expect(within(shown).getByText("1 report")).toBeTruthy();
    expect(within(shown).queryByText("Hidden")).toBeNull();
    expect(within(shown).getByRole("button", { name: "Hide" })).toBeTruthy();
    expect(within(shown).getByText("All students")).toBeTruthy();
    const unansweredHead = await screen.findByRole("heading", { level: 2, name: /^Unanswered\s*2$/ });
    const table = await screen.findByRole("region", { name: /^Unanswered\s*2$/ });
    expect(table.getAttribute("aria-labelledby")).toBe(unansweredHead.id);
    const heads = within(table).getAllByRole("columnheader").map((h) => h.textContent);
    expect(heads).toEqual(["Question", "Topic", "Scheme", "Sem", "Branch", "Times asked", "Action"]);
    const cells = within(within(table).getAllByRole("row")[1]!).getAllByRole("cell");
    expect(cells.slice(0, 6).map((c) => c.textContent)).toEqual(["Is there a dress code?", "Exam day", "2022", "5", "CS", "4"]);
    expect(within(cells[6]!).getByRole("button", { name: "Done: Is there a dress code?" })).toBeTruthy();
    const second = within(within(table).getAllByRole("row")[2]!).getAllByRole("cell");
    expect(second[1]!.textContent).toBe("");
    expect(screen.getByText("Exam questions that no document answers. The most asked come first.")).toBeTruthy();
  });

  it("marks an answer correct and reloads the list", async () => {
    const fetchMock = routeFetch({
      "GET /api/admin/answers?reported=true": [json(REPORTED), json([REPORTED[1]])],
      "GET /api/admin/unanswered": json([]),
      "PATCH /api/admin/answers/21": json({ ...REPORTED[0], reports: 0, is_valid: true }),
    });
    renderAt("/admin/questions");
    const card = await screen.findByRole("article", { name: "tumtum grace marks rules" });
    await userEvent.click(within(card).getByRole("button", { name: "Mark correct" }));
    await waitFor(() =>
      expect(screen.queryByRole("article", { name: "tumtum grace marks rules" })).toBeNull(),
    );
    expect(screen.queryByRole("status")).toBeNull();
    expect(jsonBody(callsTo(fetchMock, "PATCH", "/api/admin/answers/21")[0])).toEqual({ is_valid: true });
    expect(callsTo(fetchMock, "GET", "/api/admin/answers?reported=true").length).toBe(2);
    expect(screen.getByRole("heading", { level: 2, name: /^Unanswered\s*0$/ })).toBeTruthy();
    expect(screen.queryByText(/no document answers/)).toBeNull();
  });

  it("edits an answer's text", async () => {
    const fetchMock = routeFetch({
      "GET /api/admin/answers?reported=true": [json(REPORTED), json([REPORTED[0]])],
      "GET /api/admin/unanswered": json([]),
      "PATCH /api/admin/answers/22": json({ ...REPORTED[1], answer_text: "Apply two weeks before." }),
    });
    renderAt("/admin/questions");
    const card = await screen.findByRole("article", { name: "slithy scribe request" });
    expect(screen.queryByRole("status")).toBeNull();
    await userEvent.click(within(card).getByRole("button", { name: "Edit" }));
    const box = within(card).getByLabelText("Answer") as HTMLTextAreaElement;
    expect(box.value).toBe("Apply a week before.");
    expect(within(card).getAllByRole("button").map((b) => b.textContent)).toEqual(["Save", "Cancel"]);
    expect(within(card).queryByText("Answer")).toBeNull();
    await userEvent.clear(box);
    await userEvent.type(box, "Apply two weeks before.");
    await userEvent.click(within(card).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(callsTo(fetchMock, "PATCH", "/api/admin/answers/22").length).toBe(1));
    expect(jsonBody(callsTo(fetchMock, "PATCH", "/api/admin/answers/22")[0])).toEqual({
      answer_text: "Apply two weeks before.",
    });
    await waitFor(() =>
      expect(screen.queryByRole("article", { name: "slithy scribe request" })).toBeNull(),
    );
    expect(screen.getByRole("status").textContent).toBe("Saved. Students see this answer now.");
  });

  it("says plainly when an action fails with no reason given", async () => {
    routeFetch({
      "GET /api/admin/answers?reported=true": json(REPORTED),
      "GET /api/admin/unanswered": json([]),
      "PATCH /api/admin/answers/22": new Response("", { status: 500 }),
    });
    renderAt("/admin/questions");
    const card = await screen.findByRole("article", { name: "slithy scribe request" });
    await userEvent.click(within(card).getByRole("button", { name: "Hide" }));
    expect((await within(card).findByRole("alert")).textContent).toBe("Not saved. Try again.");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it.each([
    ["reported", json({ detail: "boom" }, 500), json([])],
    ["unanswered", json([]), json({ detail: "boom" }, 500)],
  ])("says when the %s list did not load", async (_, reported, unanswered) => {
    routeFetch({
      "GET /api/admin/answers?reported=true": reported,
      "GET /api/admin/unanswered": unanswered,
    });
    renderAt("/admin/questions");
    expect((await screen.findByRole("alert")).textContent).toBe("Could not load. Reload the page.");
  });

  it("names every kind of all-audience in plain words", async () => {
    routeFetch({
      "GET /api/admin/answers?reported=true": json([
        { ...REPORTED[1], id: 31, question_text: "borogove timetable", branch: "CS" },
      ]),
      "GET /api/admin/unanswered": json([]),
    });
    renderAt("/admin/questions");
    const card = await screen.findByRole("article", { name: "borogove timetable" });
    expect(within(card).getByText("All schemes · All semesters · CS")).toBeTruthy();
  });

  it("hides an answer and shows a failure in its card", async () => {
    routeFetch({
      "GET /api/admin/answers?reported=true": json(REPORTED),
      "GET /api/admin/unanswered": json([]),
      "PATCH /api/admin/answers/22": json({ detail: "answer not found" }, 404),
    });
    renderAt("/admin/questions");
    const card = await screen.findByRole("article", { name: "slithy scribe request" });
    await userEvent.click(within(card).getByRole("button", { name: "Hide" }));
    expect((await within(card).findByRole("alert")).textContent).toContain("answer not found");
  });

  it("names a card with no saved question in words", async () => {
    routeFetch({
      "GET /api/admin/answers?reported=true": json([{ ...REPORTED[1], id: 30, question_text: null }]),
      "GET /api/admin/unanswered": json([]),
    });
    renderAt("/admin/questions");
    const card = await screen.findByRole("article", { name: "No question saved" });
    expect(within(card).getByText("No question saved")).toBeTruthy();
  });

  it("says when there is nothing to show", async () => {
    routeFetch({
      "GET /api/admin/answers?reported=true": json([]),
      "GET /api/admin/unanswered": json([]),
    });
    renderAt("/admin/questions");
    await screen.findByRole("heading", { level: 2, name: /^Reported answers\s*0$/ });
    await waitFor(() => expect(screen.getAllByText("None.").length).toBe(2));
    expect(screen.getByRole("heading", { level: 2, name: /^Unanswered\s*0$/ })).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByText("No reported answers.")).toBeNull();
  });
});
