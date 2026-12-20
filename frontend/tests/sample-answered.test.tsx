import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../src/App";
import { PENDING, callsTo, routeFetch } from "./admin-helpers";
import { block, json, mockFetch, stream } from "./helpers";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>,
  );
}

async function fillUpload() {
  await screen.findByText("No documents.");
  await userEvent.upload(
    screen.getByLabelText("File"),
    new File(["%PDF"], "rules.pdf", { type: "application/pdf" }),
  );
  await userEvent.type(screen.getByLabelText("Title"), "Revised exam day rules");
  fireEvent.change(screen.getByLabelText("Issued on"), { target: { value: "2026-12-01" } });
  await userEvent.selectOptions(screen.getByLabelText("Scheme"), "2022");
  await userEvent.selectOptions(screen.getByLabelText("Semester"), "all");
}

function uploadRoutes() {
  return routeFetch({
    "GET /api/admin/documents": json([]),
    "POST /api/admin/documents": json({ id: 9, pieces: 2 }, 201),
    "GET /api/admin/documents/9": json(PENDING),
  });
}

async function sentSample(fetchMock: ReturnType<typeof routeFetch>) {
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));
  await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
  const form = callsTo(fetchMock, "POST", "/api/admin/documents")[0]?.[1]?.body as FormData;
  return form.get("is_sample");
}

describe("sample documents", () => {
  it("names a sample document in the source line of an answer", async () => {
    mockFetch([
      () =>
        stream([
          block("done", {
            answer_id: 7,
            answer: "Rs 500",
            sources: [
              { title: "Fees circular", issued_on: "2026-12-01", page_no: 2, sample: true },
              { title: "Time table", issued_on: null, page_no: 3 },
            ],
            path: "new",
          }),
        ]),
    ]);
    localStorage.setItem("exam.scheme", "2022");
    localStorage.setItem("exam.semester", "5");
    localStorage.setItem("exam.branch", "CS");
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "What is the late fee?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    const log = screen.getByRole("log");
    await within(log).findByText("Rs 500");
    expect(
      within(log).getByText("Source: Fees circular (Sample), page 2; Time table, page 3"),
    ).toBeTruthy();
  });

  it("uploads a document as not a sample unless the box is ticked", async () => {
    const fetchMock = uploadRoutes();
    renderAt("/admin");
    await fillUpload();
    const box = screen.getByRole("checkbox", { name: "Sample document" }) as HTMLInputElement;
    expect(box.checked).toBe(false);
    expect(await sentSample(fetchMock)).toBe("false");
  });

  it("uploads a ticked document as a sample", async () => {
    const fetchMock = uploadRoutes();
    renderAt("/admin");
    await fillUpload();
    await userEvent.click(screen.getByRole("checkbox", { name: "Sample document" }));
    expect(await sentSample(fetchMock)).toBe("true");
  });
});

describe("answered questions", () => {
  it("links an unanswered question to the document that now answers it", async () => {
    const row = { scheme: "2022", semester: "5", branch: "CS", category: "Exam day" };
    routeFetch({
      "GET /api/admin/answers?reported=true": json([]),
      "GET /api/admin/unanswered": json([
        { ...row, id: 1, question_text: "Can I write in Hindi?", asked_count: 1 },
        {
          ...row,
          id: 2,
          question_text: "Is there a dress code?",
          asked_count: 4,
          answered_by: { id: 12, title: "Dress code notice" },
        },
      ]),
    });
    renderAt("/admin/questions");
    const table = await screen.findByRole("region", { name: /^Unanswered\s*2$/ });
    const rows = within(table).getAllByRole("row");
    expect(within(rows[1]!).queryByRole("link")).toBeNull();
    const link = within(rows[2]!).getByRole("link", { name: "Dress code notice" });
    expect(link.getAttribute("href")).toBe("/admin/documents/12");
    expect(within(rows[2]!).getAllByRole("cell")[0]!.textContent).toContain("Answered by");
    expect(within(rows[2]!).getByRole("button", { name: "Done: Is there a dress code?" })).toBeTruthy();
  });
});
