import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../src/App";
import { PENDING, approvedCopy, callsTo, jsonBody, routeFetch } from "./admin-helpers";
import { json } from "./helpers";

const DOCUMENT = "/api/admin/documents/9";
const CLEAR = PENDING.pieces[0]!;
const SIMILAR = { ...PENDING.pieces[1]!, branch: "CS" };

const withMatches = (...similarities: number[]) => ({
  ...SIMILAR,
  matches: similarities.map((similarity, i) => ({ ...SIMILAR.matches[0]!, id: 5 + i, similarity })),
});

async function open(document: object, routes: Parameters<typeof routeFetch>[0] = {}) {
  const fetchMock = routeFetch({ [`GET ${DOCUMENT}`]: json(document), ...routes });
  render(
    <MemoryRouter initialEntries={["/admin/documents/9"]}>
      <AppRoutes />
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
  return fetchMock;
}

const review = (...pieces: object[]) => ({ ...PENDING, pieces });
const piece = (n: number) => screen.getByRole("article", { name: `Piece ${n}` });
const approve = () => screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement;
const actions = (n: number) =>
  within(within(piece(n)).getByRole("group", { name: "Action" })).getAllByRole("radio") as HTMLInputElement[];
const picked = (n: number) => actions(n).filter((radio) => radio.checked).map((radio) => radio.value);

describe("the result of an approval", () => {
  it.each([
    [[], [], "Approved."],
    [[8], [8], "Approved. 1 saved answer cleared."],
    [[8, 9], [9, 10], "Approved. 3 saved answers cleared."],
  ])("counts each saved answer once: %j and %j", async (invalidated, blocked, text) => {
    await open(review(CLEAR), {
      [`GET ${DOCUMENT}`]: [json(review(CLEAR)), json(approvedCopy())],
      [`POST ${DOCUMENT}/approve`]: json({ invalidated, blocked }),
    });
    await userEvent.click(approve());
    expect((await screen.findByRole("status")).textContent).toBe(text);
  });

  it("goes away when Withdraw is pressed", async () => {
    await open(review(CLEAR), {
      [`GET ${DOCUMENT}`]: [json(review(CLEAR)), json(approvedCopy())],
      [`POST ${DOCUMENT}/approve`]: json({ invalidated: [], blocked: [] }),
    });
    await userEvent.click(approve());
    await userEvent.click(await screen.findByRole("button", { name: "Withdraw" }));
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByText("Students will stop getting answers from this document.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Withdraw document" })).toBeTruthy();
  });
});

describe("the audience in words", () => {
  it.each([
    ["all", "all", "all", "All students"],
    ["all", "all", "CS", "All schemes, all semesters, CS"],
    ["2022", "all", "all", "Scheme 2022, all semesters, all branches"],
    ["all", "5", "all", "All schemes, semester 5, all branches"],
    ["2022", "5", "CS", "Scheme 2022, semester 5, CS"],
  ])("%s, %s, %s", async (scheme, semester, branch, words) => {
    const approved = { ...CLEAR, scheme, semester, branch, status: "approved" };
    await open({ ...review(approved), status: "approved" });
    expect(within(piece(1)).getByText(words)).toBeTruthy();
  });

  it("is the same for a similar piece", async () => {
    const match = { ...SIMILAR.matches[0]!, scheme: "all", semester: "all", branch: "all" };
    await open(review({ ...SIMILAR, matches: [match] }));
    expect(within(piece(1)).getByText("All students")).toBeTruthy();
  });
});

describe("the pieces to fix", () => {
  it("are counted, and the link goes to the first one", async () => {
    await open(review(CLEAR, { ...CLEAR, id: 13, branch: null }, { ...CLEAR, id: 14, scheme: null }));
    await userEvent.click(screen.getByRole("link", { name: "2 pieces to fix" }));
    expect(document.activeElement).toBe(piece(2));
    await userEvent.click(within(piece(2)).getByRole("radio", { name: "Skip" }));
    await userEvent.click(screen.getByRole("link", { name: "1 piece to fix" }));
    expect(document.activeElement).toBe(piece(3));
    await userEvent.click(within(piece(3)).getByRole("radio", { name: "Skip" }));
    expect(screen.queryByRole("link", { name: /to fix$/ })).toBeNull();
    expect(approve().disabled).toBe(false);
  });

  it.each([
    ["Scheme", "Pick a scheme"],
    ["Semester", "Pick a semester"],
    ["Branch", "Pick a branch"],
    ["Category", "Pick a category"],
  ])("name the missing %s", async (label, message) => {
    await open(review({ ...CLEAR, [label.toLowerCase()]: null }));
    expect(within(piece(1)).getByText(message)).toBeTruthy();
    const select = within(piece(1)).getByLabelText(label) as HTMLSelectElement;
    expect(select.selectedOptions[0]!.textContent).toBe("Pick");
  });
});

describe("saving a piece", () => {
  it("is offered only while the piece has a change", async () => {
    await open(review(CLEAR, { ...CLEAR, id: 13 }));
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
    const text = within(piece(2)).getByLabelText("Text");
    await userEvent.type(text, "!");
    expect(within(piece(2)).getByRole("button", { name: "Save changes" })).toBeTruthy();
    expect(within(piece(1)).queryByRole("button", { name: "Save changes" })).toBeNull();
    await userEvent.type(text, "{Backspace}");
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
  });

  it("keeps the keyboard in the piece when the button goes", async () => {
    await open(review(CLEAR, { ...CLEAR, id: 13 }), {
      "PATCH /api/admin/chunks/13": json({ ...CLEAR, id: 13, text: `${CLEAR.text}!` }),
    });
    await userEvent.type(within(piece(2)).getByLabelText("Text"), "!");
    await userEvent.click(within(piece(2)).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull());
    expect(document.activeElement).toBe(piece(2));
  });

  it("keeps the button and says why when it fails", async () => {
    await open(review(CLEAR), { "PATCH /api/admin/chunks/11": json({ detail: "piece is not pending" }, 409) });
    await userEvent.type(within(piece(1)).getByLabelText("Text"), "!");
    await userEvent.click(within(piece(1)).getByRole("button", { name: "Save changes" }));
    expect((await within(piece(1)).findByRole("alert")).textContent).toContain("piece is not pending");
    expect(within(piece(1)).getByRole("button", { name: "Save changes" })).toBeTruthy();
  });
});

describe("a piece that is close to an approved one", () => {
  it.each([[[0.9]], [[0.896]], [[1]], [[0.8, 0.93]]])("waits for an action at %j", async (similarities) => {
    await open(review(CLEAR, withMatches(...similarities)));
    expect(picked(1)).toEqual(["add"]);
    expect(picked(2)).toEqual([]);
    expect(within(piece(2)).getByText("Pick an action")).toBeTruthy();
    expect(within(piece(1)).queryByText("Pick an action")).toBeNull();
    expect(approve().disabled).toBe(true);
    expect(screen.getByRole("link", { name: "1 piece to fix" })).toBeTruthy();
  });

  it("marks the missing action like a missing label", async () => {
    await open(review({ ...withMatches(0.95), branch: null }));
    const label = within(piece(1)).getByText("Pick a branch");
    const action = within(piece(1)).getByText("Pick an action");
    expect(action.className).toBe(label.className);
    expect(action.querySelector("svg")).toBeTruthy();
  });

  it.each([[[0.894]], [[0.75, 0.8]], [[]]])("starts on Add at %j", async (similarities) => {
    await open(review(withMatches(...similarities)));
    expect(picked(1)).toEqual(["add"]);
    expect(approve().disabled).toBe(false);
  });

  it.each([
    ["Add", { chunk_id: 12, action: "add" }],
    ["Replace", { chunk_id: 12, action: "replace", target_id: 5 }],
    ["Update", { chunk_id: 12, action: "update", target_id: 5 }],
    ["Skip", { chunk_id: 12, action: "skip" }],
  ])("can be approved once %s is picked", async (name, action) => {
    const fetchMock = await open(review(withMatches(0.95)), {
      [`GET ${DOCUMENT}`]: [json(review(withMatches(0.95))), json(approvedCopy())],
      [`POST ${DOCUMENT}/approve`]: json({ invalidated: [], blocked: [] }),
    });
    await userEvent.click(within(piece(1)).getByRole("radio", { name }));
    expect(within(piece(1)).queryByText("Pick an action")).toBeNull();
    await userEvent.click(approve());
    await screen.findByText("Approved.");
    expect(jsonBody(callsTo(fetchMock, "POST", `${DOCUMENT}/approve`)[0])).toEqual({ actions: [action] });
  });
});
