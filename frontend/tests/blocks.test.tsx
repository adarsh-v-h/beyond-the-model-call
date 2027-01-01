import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../src/App";
import { callsTo, held, jsonBody, routeFetch } from "./admin-helpers";
import {
  CHART,
  DATES,
  DATES_TEXT,
  PICTURE,
  TABLES,
  TIMETABLE,
  approvedTables,
  block,
  cell,
  changed,
  piece,
  withCells,
} from "./block-helpers";
import { json } from "./helpers";

const DOCUMENT = "/api/admin/documents/9";
const DATES_URL = "/api/admin/blocks/21";
const TIMES_URL = "/api/admin/blocks/24";

async function open(document: object = TABLES, routes: Parameters<typeof routeFetch>[0] = {}) {
  const fetchMock = routeFetch({ [`GET ${DOCUMENT}`]: json(document), ...routes });
  render(
    <MemoryRouter initialEntries={["/admin/documents/9"]}>
      <AppRoutes />
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { level: 1, name: "Revised exam day rules" });
  return fetchMock;
}

const only = (...blocks: object[]) => ({ ...TABLES, pieces: [], blocks });
const dates = () => screen.getByRole("article", { name: "Table: Supplementary dates" });
const times = () => screen.getByRole("article", { name: "Table: Exam timetable" });
const names = () => screen.getAllByRole("article").map((one) => one.getAttribute("aria-label"));
const region = (card: HTMLElement) => within(card).getByRole("region");
const cellOf = (card: HTMLElement, name: RegExp, index = 0) =>
  within(region(card)).getAllByRole("button", { name })[index] as HTMLButtonElement;
const field = () => screen.getByRole("textbox", { name: /(row|column) \d/ }) as HTMLInputElement;
const noField = () => screen.queryByRole("textbox", { name: /(row|column) \d/ });
const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;
const noButton = (name: string) => screen.queryByRole("button", { name });
const sent = (fetchMock: ReturnType<typeof routeFetch>, url: string) =>
  callsTo(fetchMock, "PATCH", url).map((call) => jsonBody(call).edits);
const reply = (changedBlock: object, ...pieces: object[]) => json({ block: changedBlock, pieces });
const pieceOf = (id: number) => TABLES.pieces.find((one) => one.id === id)!;
const mark = () => document.querySelector<HTMLElement>(".page-mark");
const shownPage = () => screen.getByRole("img", { name: /^Page \d of/ }).getAttribute("src");
const pageOne = `${DOCUMENT}/pages/1`;
const pageTwo = `${DOCUMENT}/pages/2`;

describe("the order of a document with tables", () => {
  it("goes page by page, text first, then the blocks with their own pieces", async () => {
    await open();
    expect(names()).toEqual([
      "Piece 1",
      "Table: Supplementary dates",
      "Piece 2",
      "Chart 1",
      "Piece 3",
      "Piece 4",
      "Picture: Where to upload",
      "Table: Exam timetable",
      "Piece 5",
    ]);
    expect(within(dates()).getByRole("article", { name: "Piece 2" })).toBeTruthy();
    expect(within(dates()).queryByRole("article", { name: "Piece 1" })).toBeNull();
    const fourth = screen.getByRole("article", { name: "Piece 4" });
    expect((within(fourth).getByLabelText("Text") as HTMLTextAreaElement).value).toBe(
      "All exams are in the main block.",
    );
  });

  it("sorts the blocks by page and position, and counts the nameless ones by kind", async () => {
    const bare = { ...DATES, title: null };
    await open(
      only(
        { ...bare, id: 3, page_no: 2, position: 0 },
        { ...CHART, id: 4, page_no: 1, position: 5 },
        { ...bare, id: 5, page_no: 1, position: 2 },
      ),
    );
    expect(names()).toEqual(["Table 1", "Chart 1", "Table 2"]);
    const first = screen.getByRole("article", { name: "Table 1" });
    expect(region(first).getAttribute("aria-label")).toBe("Table 1, as read");
    expect(within(first).getByRole("img").getAttribute("src")).toBe("/api/admin/blocks/5/image");
  });

  it("names a chart with a title and a picture without one", async () => {
    await open(only({ ...CHART, title: "Pass percentage" }, { ...PICTURE, title: null }));
    expect(names()).toEqual(["Chart: Pass percentage", "Picture 1"]);
  });

  it("puts a piece without a page first, and then starts at page 1", async () => {
    const loose = { ...piece(39, 1, null, "No page."), page_no: null };
    await open({ ...TABLES, blocks: [PICTURE], pieces: [piece(35, 2, null, "Page two."), loose] });
    expect(names()).toEqual(["Piece 1", "Piece 2", "Picture: Where to upload"]);
    expect(within(screen.getByRole("article", { name: "Piece 1" })).getByDisplayValue("No page.")).toBeTruthy();
    expect(shownPage()).toBe(pageOne);
  });

  it("starts at the page of the first thing in the list", async () => {
    await open(only(PICTURE));
    expect(shownPage()).toBe(pageTwo);
  });

  it("shows a piece whose block is not in the list like any other", async () => {
    await open({ ...TABLES, blocks: [PICTURE], pieces: [piece(31, 1, 99, "Lost table.")] });
    expect(names()).toEqual(["Piece 1", "Picture: Where to upload"]);
    expect(screen.getByDisplayValue("Lost table.")).toBeTruthy();
  });
});

describe("the head of a block", () => {
  it("counts what is left to check by its kind", async () => {
    const cells = [
      cell(0, 0, "Date"),
      cell(1, 0, "", { check: "empty" }),
      cell(2, 0, "9 am", { rows: 2, check: "joined" }),
      cell(4, 0, "BC5501", { check: "unsure" }),
      cell(5, 0, "BC5502", { check: "unsure" }),
      cell(6, 0, "", { checked: true }),
    ];
    const doubt = { ...changed(CHART, 1, 1, { check: "unsure" }), id: 25, title: "Results" };
    await open({ ...TABLES, blocks: [withCells(DATES, cells, 7, 1), TIMETABLE, CHART, doubt] });
    expect(within(screen.getByRole("article", { name: "Chart: Results" })).getByText("1 cell to compare")).toBeTruthy();
    expect(screen.getByRole("link", { name: "7 cells to check" })).toBeTruthy();
    const state = "1 empty cell, 1 joined cell to check, 2 cells to compare";
    expect(within(dates()).getByText(state)).toBeTruthy();
    expect(within(times()).getByText("2 joined cells to check")).toBeTruthy();
    expect(within(screen.getByRole("article", { name: "Chart 1" })).getByText("Nothing to check")).toBeTruthy();
  });

  it("says one cell to compare and several empty ones", async () => {
    await open();
    expect(within(dates()).getByText("2 empty cells, 1 cell to compare")).toBeTruthy();
  });

  it("shows a picture as not read, with its crop and no table", async () => {
    await open();
    const card = screen.getByRole("article", { name: "Picture: Where to upload" });
    expect(within(card).getByText("Not read")).toBeTruthy();
    expect(within(card).queryByText("Nothing to check")).toBeNull();
    expect(within(card).queryByRole("region")).toBeNull();
    const crop = within(card).getByRole("img", { name: "Picture: Where to upload cut from page 2" });
    expect(crop.getAttribute("src")).toBe("/api/admin/blocks/23/image");
  });

  it("leaves the crop out when there is none", async () => {
    await open();
    expect(within(times()).queryByRole("img")).toBeNull();
    expect(within(dates()).getByRole("img", { name: "Table: Supplementary dates cut from page 1" })).toBeTruthy();
  });
});

describe("the outline on the page image", () => {
  it("marks the block that is used and follows its page", async () => {
    await open();
    expect(mark()).toBeNull();
    await userEvent.click(within(dates()).getByText("Supplementary dates"));
    expect(shownPage()).toBe(pageOne);
    expect(document.querySelectorAll(".page-mark").length).toBe(1);
    expect(mark()!.getAttribute("aria-hidden")).toBe("true");
    const { left, top, width, height } = mark()!.style;
    expect([left, top, width, height]).toEqual(["10%", "20%", "50%", "25%"]);
    act(() => cellOf(times(), /2\.00 pm/).focus());
    expect(shownPage()).toBe(pageTwo);
    expect(document.querySelectorAll(".page-mark").length).toBe(1);
    expect(mark()!.style.top).toBe("11.5%");
  });

  it("goes away for a piece of text, a block without a place and another page", async () => {
    await open();
    const user = userEvent.setup();
    const use = () => user.click(within(dates()).getByText("Supplementary dates"));
    await use();
    expect(mark()).toBeTruthy();
    await user.click(within(screen.getByRole("article", { name: "Piece 1" })).getByLabelText("Text"));
    expect(mark()).toBeNull();
    await use();
    await user.click(within(screen.getByRole("group", { name: "Page" })).getByRole("radio", { name: "2" }));
    expect(shownPage()).toBe(pageTwo);
    expect(mark()).toBeNull();
    await user.click(within(screen.getByRole("group", { name: "Page" })).getByRole("radio", { name: "1" }));
    expect(mark()).toBeNull();
    await use();
    await user.click(screen.getByText("Where to upload"));
    expect(shownPage()).toBe(pageTwo);
    expect(mark()).toBeNull();
  });

  it("stays on the table when a piece of that table is used", async () => {
    await open();
    await userEvent.selectOptions(
      within(screen.getByRole("article", { name: "Piece 5" })).getByLabelText("Branch"),
      "CS",
    );
    expect(shownPage()).toBe(pageTwo);
    expect(mark()!.style.left).toBe("6%");
  });

  it("works for an approved document too", async () => {
    await open(approvedTables());
    await userEvent.click(within(times()).getByText("Exam timetable"));
    expect(shownPage()).toBe(pageTwo);
    expect(mark()).toBeTruthy();
  });
});

describe("the table as read", () => {
  it("is a real table in a named region that the keyboard can scroll", async () => {
    await open();
    const box = region(dates());
    expect(box.getAttribute("aria-label")).toBe("Supplementary dates, as read");
    expect(box.tabIndex).toBe(0);
    const heads = within(box).getAllByRole("columnheader") as HTMLTableCellElement[];
    expect(heads.map((one) => one.textContent)).toEqual(["Date", "Subject code", "Fee"]);
    expect(heads.every((one) => one.scope === "col" && one.closest("thead"))).toBe(true);
    const rows = within(box).getAllByRole("row") as HTMLTableRowElement[];
    expect(rows.map((row) => row.cells.length)).toEqual([3, 3, 2, 3]);
    expect(cellOf(dates(), /12-01-2027/).closest("td")!.rowSpan).toBe(2);
  });

  it("puts cells in their place whatever order they come in", async () => {
    const cells = [...(DATES.table as { cells: ReturnType<typeof cell>[] }).cells].reverse();
    await open(only(withCells(DATES, cells)));
    const rows = within(region(dates())).getAllByRole("row") as HTMLTableRowElement[];
    expect(rows[0]!.cells[0]!.textContent).toBe("Date");
    expect(rows[1]!.cells[1]!.textContent).toBe("BCS501");
    expect(rows[3]!.cells[1]!.textContent).toBe("BCS503");
  });

  it("handles two header rows and a table without any", async () => {
    const two = [
      cell(0, 0, "Exam", { columns: 2 }),
      cell(0, 2, "Fee", { rows: 2 }),
      cell(1, 0, "Date"),
      cell(1, 1, "Time"),
      cell(2, 0, "12-01-2027"),
      cell(2, 1, "9.30 am"),
      cell(2, 2, "500"),
    ];
    const none = [cell(0, 0, "Mon"), cell(0, 1, "Tue")];
    await open(only(withCells(DATES, two, 3, 3, 2), withCells(TIMETABLE, none, 1, 2, 0)));
    const heads = within(region(dates())).getAllByRole("columnheader") as HTMLTableCellElement[];
    expect(heads.map((one) => [one.textContent, one.scope, one.colSpan, one.rowSpan])).toEqual([
      ["ExamCovers 2 columns", "colgroup", 2, 1],
      ["FeeCovers 2 rows", "col", 1, 2],
      ["Date", "col", 1, 1],
      ["Time", "col", 1, 1],
    ]);
    expect(within(region(times())).queryAllByRole("columnheader")).toEqual([]);
    expect(region(times()).querySelector("thead")).toBeNull();

    await userEvent.click(cellOf(dates(), /9\.30 am/));
    expect(screen.getByLabelText("Exam, Time, row 1")).toBe(field());
    await userEvent.click(cellOf(dates(), /500/));
    expect(screen.getByLabelText("Fee, row 1")).toBe(field());
    await userEvent.click(cellOf(dates(), /^Time/));
    expect(screen.getByLabelText("Heading, column 2")).toBe(field());
    await userEvent.click(cellOf(times(), /Tue/));
    expect(screen.getByLabelText("Column 2, row 1")).toBe(field());
  });

  it.each([
    [cell(1, 0, "", { check: "empty" }), "Empty", true],
    [cell(1, 0, "", { checked: true }), "Blank in the document", false],
    [cell(1, 0, "x", { rows: 2, check: "joined" }), "xNo line here. Covers 2 rows", false],
    [cell(1, 0, "x", { rows: 2 }), "xCovers 2 rows", false],
    [cell(1, 0, "x", { columns: 2 }), "xCovers 2 columns", false],
    [cell(1, 0, "x", { rows: 2, columns: 3 }), "xCovers 2 rows and 3 columns", false],
    [cell(1, 0, "x", { check: "unsure" }), "xCheck the spelling", true],
    [cell(1, 0, "x", { read: "600", checked: true }), "xEdited, was 600", false],
    [cell(1, 0, "x", { read: "", checked: true }), "xEdited, was empty", false],
    [cell(1, 0, "", { read: "600", checked: true }), "Blank in the documentEdited, was 600", false],
    [cell(1, 0, "", { rows: 2, check: "empty" }), "EmptyCovers 2 rows", true],
    [cell(1, 0, "x", { rows: 2, read: "y", check: "unsure" }), "xCovers 2 rowsCheck the spellingEdited, was y", true],
    [cell(1, 0, "x"), "x", false],
  ])("says what a cell is (%#)", async (one, text, icon) => {
    await open(only(withCells(DATES, [cell(0, 0, "Date", { columns: 3 }), one], 3, 3)));
    const shown = region(dates()).querySelector<HTMLElement>("tbody button")!;
    expect(shown.textContent).toBe(text);
    expect(shown.querySelector("svg") !== null).toBe(icon);
  });

  it("keeps a quiet blank quiet, with a name for screen readers", async () => {
    await open(only(withCells(DATES, [cell(0, 0, "Date"), cell(1, 0, "")], 2, 1)));
    const quiet = cellOf(dates(), /^Empty$/);
    expect(quiet.querySelector("svg")).toBeNull();
    expect(quiet.querySelector(".visually-hidden")!.textContent).toBe("Empty");
    await userEvent.click(quiet);
    expect(button("Blank in the document").disabled).toBe(false);
  });

  it("is plain text with the same marks once the document is not pending", async () => {
    await open(approvedTables());
    expect(within(region(dates())).queryAllByRole("button")).toEqual([]);
    expect(region(dates()).textContent).toContain("Check the spelling");
    expect(within(region(dates())).getAllByText("Empty").length).toBe(2);
    expect(region(times()).textContent).toContain("No line here. Covers 3 rows");
    expect(noButton("Joined cells are right")).toBeNull();
    expect(screen.queryByRole("link", { name: /to check/ })).toBeNull();
  });
});

describe("the editor of a cell", () => {
  it("opens under its table with the focus in the field, one at a time", async () => {
    await open();
    const missing = cellOf(dates(), /^Empty$/, 1);
    expect(missing.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(missing);
    expect(screen.getByLabelText("Date, row 3")).toBe(field());
    expect(dates().contains(field())).toBe(true);
    expect(region(dates()).contains(field())).toBe(false);
    expect(document.activeElement).toBe(field());
    expect(field().maxLength).toBe(500);
    await userEvent.type(field(), "typed");
    await userEvent.click(cellOf(times(), /2\.00 pm/));
    expect(screen.getAllByRole("button", { expanded: true })).toEqual([cellOf(times(), /2\.00 pm/)]);
    expect(field().value).toBe("2.00 pm");
    await userEvent.click(cellOf(times(), /BCS506/));
    expect(field().value).toBe("BCS506");
    expect(screen.getByLabelText("Code, row 3")).toBe(field());
  });

  it.each(["button", "Enter"])("saves the text with the %s and returns to the cell", async (how) => {
    const filled = changed(DATES, 3, 0, { text: "14-01-2027", read: "", checked: true, check: null });
    const fetchMock = await open(TABLES, { [`PATCH ${DATES_URL}`]: reply(filled, pieceOf(32)) });
    await userEvent.click(cellOf(dates(), /^Empty$/, 1));
    await userEvent.type(field(), "14-01-2027");
    if (how === "Enter") await userEvent.keyboard("{Enter}");
    else await userEvent.click(button("Save"));
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, DATES_URL)).toEqual([[{ row: 3, column: 0, text: "14-01-2027" }]]);
    const saved = cellOf(dates(), /14-01-2027/);
    expect(saved.textContent).toBe("14-01-2027Edited, was empty");
    expect(document.activeElement).toBe(saved);
    expect(within(dates()).getByText("1 empty cell, 1 cell to compare")).toBeTruthy();
    expect(within(times()).getByText("2 joined cells to check")).toBeTruthy();
  });

  it("sends the text also when it did not change", async () => {
    const fetchMock = await open(TABLES, { [`PATCH ${DATES_URL}`]: reply(DATES, pieceOf(32)) });
    await userEvent.click(cellOf(dates(), /BCS503/));
    await userEvent.click(button("Save"));
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, DATES_URL)).toEqual([[{ row: 3, column: 1, text: "BCS503" }]]);
  });

  it("marks a blank as blank in the document", async () => {
    const seen = changed(DATES, 2, 2, { checked: true, check: null });
    const fetchMock = await open(TABLES, { [`PATCH ${DATES_URL}`]: reply(seen, pieceOf(32)) });
    await userEvent.click(cellOf(dates(), /^Empty$/, 0));
    expect(noButton("This is right")).toBeNull();
    await userEvent.click(button("Blank in the document"));
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, DATES_URL)).toEqual([[{ row: 2, column: 2, checked: true }]]);
    const marked = cellOf(dates(), /Blank in the document/);
    expect(document.activeElement).toBe(marked);
    await userEvent.click(marked);
    expect(screen.getAllByRole("button", { name: "Blank in the document" })).toEqual([marked]);
  });

  it("accepts a doubtful text as right, and offers that only for a doubt", async () => {
    const seen = changed(DATES, 2, 1, { checked: true, check: null });
    const fetchMock = await open(TABLES, { [`PATCH ${DATES_URL}`]: reply(seen, pieceOf(32)) });
    await userEvent.click(cellOf(dates(), /BCS503/));
    expect(noButton("This is right")).toBeNull();
    expect(noButton("Blank in the document")).toBeNull();
    await userEvent.click(cellOf(dates(), /BC5502/));
    expect(noButton("Blank in the document")).toBeNull();
    await userEvent.click(button("This is right"));
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, DATES_URL)).toEqual([[{ row: 2, column: 1, checked: true }]]);
    expect(document.activeElement).toBe(cellOf(dates(), /BC5502/));
  });

  it.each(["Cancel", "Escape"])("closes without a call on %s", async (how) => {
    const fetchMock = await open();
    await userEvent.click(cellOf(dates(), /BCS503/));
    await userEvent.type(field(), "typed");
    if (how === "Escape") await userEvent.keyboard("{Escape}");
    else await userEvent.click(button("Cancel"));
    expect(noField()).toBeNull();
    expect(document.activeElement).toBe(cellOf(dates(), /BCS503/));
    expect(sent(fetchMock, DATES_URL)).toEqual([]);
    await userEvent.click(cellOf(dates(), /BCS503/));
    expect(field().value).toBe("BCS503");
  });

  it("keeps the typed text and says why when the save fails", async () => {
    const why = "this table was merged into other text; edit the text";
    await open(TABLES, { [`PATCH ${DATES_URL}`]: json({ detail: why }, 409) });
    await userEvent.click(cellOf(dates(), /^Empty$/, 1));
    await userEvent.type(field(), "14-01-2027");
    await userEvent.click(button("Save"));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe(why);
    expect(field().value).toBe("14-01-2027");
    expect(field().getAttribute("aria-describedby")!.split(" ")).toContain(alert.id);
    expect(button("Save").disabled).toBe(false);
    await userEvent.click(cellOf(dates(), /BCS503/));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("lets only Save and Cancel go on once the text differs, and holds Approve back", async () => {
    await open();
    await userEvent.click(cellOf(times(), /13-01-2027/));
    const others = ["This is right", "Split into 3 and keep the value", "Split into 3 and empty the rest", "Approve"];
    for (const name of others) expect(button(name).disabled).toBe(false);
    await userEvent.type(field(), "x");
    for (const name of others) expect(button(name).disabled).toBe(true);
    expect(button("Save").disabled).toBe(false);
    act(() => button("Save").focus());
    await userEvent.click(screen.getByRole("link", { name: "1 cell not saved" }));
    expect(document.activeElement).toBe(field());
    await userEvent.type(field(), "{Backspace}");
    for (const name of others) expect(button(name).disabled).toBe(false);
    expect(screen.queryByRole("link", { name: "1 cell not saved" })).toBeNull();
    await userEvent.click(cellOf(dates(), /^Empty$/, 0));
    await userEvent.type(field(), "500");
    expect(button("Blank in the document").disabled).toBe(true);
    await userEvent.click(button("Cancel"));
    expect(button("Approve").disabled).toBe(false);
  });

  it("waits for the call, and stays on its cell", async () => {
    const waiting = held(reply(TIMETABLE, pieceOf(34)));
    const fetchMock = await open(TABLES, { [`PATCH ${TIMES_URL}`]: waiting.reply });
    await userEvent.click(cellOf(times(), /13-01-2027/));
    await userEvent.click(button("Save"));
    const off = [
      "Save",
      "This is right",
      "Split into 3 and keep the value",
      "Split into 3 and empty the rest",
      "Cancel",
      "Joined cells are right",
      "Approve",
    ];
    for (const name of off) expect(button(name).disabled).toBe(true);
    expect(cellOf(dates(), /BCS503/).disabled).toBe(true);
    await userEvent.click(cellOf(dates(), /BCS503/));
    await userEvent.keyboard("{Escape}");
    expect(screen.getByLabelText("Date, row 1")).toBe(field());
    await act(async () => waiting.release());
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, TIMES_URL).length).toBe(1);
    expect(button("Approve").disabled).toBe(false);
  });
});

describe("splitting a joined cell", () => {
  const split = withCells(
    TIMETABLE,
    [
      cell(0, 0, "Date"),
      cell(0, 1, "Time"),
      cell(0, 2, "Code"),
      cell(1, 0, "13-01-2027"),
      cell(2, 0, "13-01-2027", { read: "", checked: true }),
      cell(3, 0, "13-01-2027", { read: "", checked: true }),
      cell(1, 1, "9.30 am", { rows: 2, check: "joined" }),
      cell(3, 1, "2.00 pm"),
      cell(1, 2, "BCS504"),
      cell(2, 2, "BCS505"),
      cell(3, 2, "BCS506"),
    ],
  );

  it("keeps the stored value in every row, in one call", async () => {
    const fetchMock = await open(TABLES, { [`PATCH ${TIMES_URL}`]: reply(split, pieceOf(34)) });
    await userEvent.click(cellOf(times(), /13-01-2027/));
    await userEvent.click(button("Split into 3 and keep the value"));
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, TIMES_URL)).toEqual([
      [
        { row: 1, column: 0, split: true },
        { row: 2, column: 0, text: "13-01-2027" },
        { row: 3, column: 0, text: "13-01-2027" },
      ],
    ]);
    expect(within(region(times())).getAllByRole("button", { name: /13-01-2027/ }).length).toBe(3);
    expect(document.activeElement).toBe(cellOf(times(), /13-01-2027/));
  });

  it("empties the rest with one edit", async () => {
    const fetchMock = await open(TABLES, { [`PATCH ${TIMES_URL}`]: reply(split, pieceOf(34)) });
    await userEvent.click(cellOf(times(), /9\.30 am/));
    await userEvent.click(button("Split into 2 and empty the rest"));
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, TIMES_URL)).toEqual([[{ row: 1, column: 1, split: true }]]);
  });

  it("covers rows and columns, row by row", async () => {
    const wide = withCells(DATES, [cell(0, 0, "Date", { columns: 3 }), cell(1, 1, "Holiday", { rows: 2, columns: 2 })]);
    const fetchMock = await open(only(wide), { [`PATCH ${DATES_URL}`]: reply(DATES) });
    await userEvent.click(cellOf(dates(), /Holiday/));
    await userEvent.click(button("Split into 4 and keep the value"));
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, DATES_URL)).toEqual([
      [
        { row: 1, column: 1, split: true },
        { row: 1, column: 2, text: "Holiday" },
        { row: 2, column: 1, text: "Holiday" },
        { row: 2, column: 2, text: "Holiday" },
      ],
    ]);
  });

  it("offers one button for a blank joined cell and none for a single cell", async () => {
    const blank = withCells(DATES, [cell(0, 0, "Date"), cell(1, 0, "", { rows: 2, check: "empty" }), cell(3, 0, "x")], 4, 1);
    const fetchMock = await open(only(blank), { [`PATCH ${DATES_URL}`]: reply(DATES) });
    await userEvent.click(cellOf(dates(), /^x/));
    expect(screen.queryByRole("button", { name: /^Split/ })).toBeNull();
    await userEvent.click(cellOf(dates(), /^Empty/));
    expect(screen.getAllByRole("button", { name: /^Split/ }).map((one) => one.textContent)).toEqual(["Split into 2"]);
    await userEvent.click(button("Split into 2"));
    await waitFor(() => expect(noField()).toBeNull());
    expect(sent(fetchMock, DATES_URL)).toEqual([[{ row: 1, column: 0, split: true }]]);
  });
});

describe("the button for all joined cells of a table", () => {
  const right = changed(changed(TIMETABLE, 1, 0, { check: null, checked: true }), 1, 1, { check: null, checked: true });

  it("marks them all in one call and moves the focus to the card", async () => {
    const waiting = held(reply(right, pieceOf(34)));
    const late = [cell(0, 0, "Date"), cell(2, 0, "b", { rows: 2, check: "joined" }), cell(1, 1, "a", { rows: 2, check: "joined" })];
    const unsorted = { ...withCells(TIMETABLE, late), position: 1 };
    const fetchMock = await open({ ...TABLES, blocks: [DATES, CHART, unsorted] }, { [`PATCH ${TIMES_URL}`]: waiting.reply });
    expect(within(dates()).queryByRole("button", { name: "Joined cells are right" })).toBeNull();
    await userEvent.click(button("Joined cells are right"));
    expect(button("Joined cells are right").disabled).toBe(true);
    expect(cellOf(dates(), /BCS503/).disabled).toBe(true);
    expect(button("Approve").disabled).toBe(true);
    await act(async () => waiting.release());
    await waitFor(() => expect(noButton("Joined cells are right")).toBeNull());
    expect(sent(fetchMock, TIMES_URL)).toEqual([
      [
        { row: 1, column: 1, checked: true },
        { row: 2, column: 0, checked: true },
      ],
    ]);
    expect(within(times()).getByText("Nothing to check")).toBeTruthy();
    expect(document.activeElement).toBe(times());
  });

  it("says why when it fails", async () => {
    await open(TABLES, { [`PATCH ${TIMES_URL}`]: json({ detail: "document is not pending" }, 409) });
    await userEvent.click(button("Joined cells are right"));
    expect((await within(times()).findByRole("alert")).textContent).toBe("document is not pending");
    expect(button("Joined cells are right").disabled).toBe(false);
  });
});

describe("the pieces of a table", () => {
  const second = () => screen.getByRole("article", { name: "Piece 2" });

  it("show their text read only, closed, with the labels and actions of today", async () => {
    const saved = { ...pieceOf(32), category: "Results" };
    const fetchMock = await open(TABLES, { "PATCH /api/admin/chunks/32": json(saved) });
    expect(within(second()).queryByLabelText("Text")).toBeNull();
    expect(within(second()).queryByRole("textbox")).toBeNull();
    const details = within(second()).getByText("Text for search").closest("details")!;
    expect(details.open).toBe(false);
    expect(details.querySelector("summary svg")).toBeTruthy();
    expect(details.textContent).toContain(DATES_TEXT);
    expect(within(second()).getByRole("group", { name: "Action" })).toBeTruthy();
    await userEvent.selectOptions(within(second()).getByLabelText("Category"), "Results");
    await userEvent.click(within(second()).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(within(second()).queryByText("Not saved")).toBeNull());
    expect(jsonBody(callsTo(fetchMock, "PATCH", "/api/admin/chunks/32")[0])).toEqual({ category: "Results" });
  });

  it("fold their text in an approved document too", async () => {
    await open(approvedTables());
    const details = within(second()).getByText("Text for search").closest("details")!;
    expect(details.open).toBe(false);
    expect(details.textContent).toContain(DATES_TEXT);
  });

  it("follow the reply, and unsaved work on the others stays", async () => {
    const more = [{ ...pieceOf(32), text: "New first line." }, piece(40, 1, 21, "New second line.")];
    const fetchMock = await open(TABLES, {
      [`PATCH ${DATES_URL}`]: [reply(DATES, ...more), reply(DATES, more[1]!)],
      [`POST ${DOCUMENT}/approve`]: json({ detail: "stop here" }, 409),
    });
    const first = () => screen.getByRole("article", { name: "Piece 1" });
    await userEvent.click(within(first()).getByRole("radio", { name: "Skip" }));
    await userEvent.click(within(second()).getByRole("radio", { name: "Skip" }));
    await userEvent.selectOptions(within(second()).getByLabelText("Category"), "Results");
    const edit = async () => {
      await userEvent.click(cellOf(dates(), /BCS503/));
      await userEvent.click(button("Save"));
      await waitFor(() => expect(noField()).toBeNull());
    };
    await edit();
    expect(within(dates()).getAllByRole("article").map((one) => one.getAttribute("aria-label"))).toEqual([
      "Piece 2",
      "Piece 3",
    ]);
    expect(second().textContent).toContain("New first line.");
    expect((within(second()).getByLabelText("Category") as HTMLSelectElement).value).toBe("Results");
    expect(within(second()).getByText("Not saved")).toBeTruthy();
    const skip = within(second()).getByRole("radio", { name: "Skip" }) as HTMLInputElement;
    expect(skip.checked).toBe(true);
    await userEvent.click(within(second()).getByRole("radio", { name: "Add" }));
    expect(screen.getByRole("link", { name: "1 piece to fix" })).toBeTruthy();
    await edit();
    expect(within(dates()).getAllByRole("article").length).toBe(1);
    expect(second().textContent).toContain("New second line.");
    expect(screen.queryByRole("link", { name: /to fix/ })).toBeNull();
    await userEvent.click(button("Approve"));
    await screen.findByText("stop here");
    const { actions } = jsonBody(callsTo(fetchMock, "POST", `${DOCUMENT}/approve`)[0]);
    expect(actions[0]).toEqual({ chunk_id: 31, action: "skip" });
    expect(actions.map((one: { chunk_id: number }) => one.chunk_id).sort()).toEqual([31, 33, 34, 35, 40]);
  });
});

describe("the approve bar with cells to check", () => {
  it("never blocks, and links to the first cell on the screen", async () => {
    await open();
    expect(button("Approve").disabled).toBe(false);
    await userEvent.click(screen.getByRole("link", { name: "5 cells to check" }));
    expect(document.activeElement).toBe(cellOf(dates(), /BC5502/));
  });

  it("finds the first cell by row and column, on the first page", async () => {
    const cells = [cell(2, 0, "", { check: "empty" }), cell(1, 1, "late", { check: "unsure" }), cell(0, 0, "Date"), cell(1, 0, "x")];
    await open(only(TIMETABLE, withCells(DATES, cells, 3, 2)));
    await userEvent.click(screen.getByRole("link", { name: "4 cells to check" }));
    expect(document.activeElement).toBe(cellOf(dates(), /late/));
  });

  it("stands next to the pieces to fix", async () => {
    const one = changed(changed(DATES, 2, 1, { check: null }), 2, 2, { check: null, checked: true });
    const pieces = [{ ...pieceOf(31), branch: null }, pieceOf(32)];
    await open({ ...TABLES, pieces, blocks: [one] });
    expect(screen.getByRole("link", { name: "1 piece to fix" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "1 cell to check" })).toBeTruthy();
    expect(button("Approve").disabled).toBe(true);
  });

  it("says nothing when no cell is left", async () => {
    await open({ ...TABLES, blocks: [CHART, PICTURE] });
    expect(screen.queryByRole("link", { name: /to check/ })).toBeNull();
  });

  it.each([
    [TABLES.blocks, [], "Approved. 2 empty cells. Students who ask about them are sent to the exam section."],
    [
      [withCells(DATES, [cell(0, 0, "", { checked: true }), cell(1, 0, "", { checked: true })], 2, 1)],
      [8],
      "Approved. 1 saved answer cleared. 1 empty cell. Students who ask about it are sent to the exam section.",
    ],
    [[TIMETABLE, withCells(DATES, [cell(0, 0, "Date"), cell(1, 0, "")], 2, 1)], [], "Approved."],
  ])("tells after Approve what happens with empty cells (%#)", async (blocks, invalidated, text) => {
    const before = { ...TABLES, blocks };
    await open(before, {
      [`GET ${DOCUMENT}`]: [json(before), json(approvedTables(blocks as ReturnType<typeof block>[]))],
      [`POST ${DOCUMENT}/approve`]: json({ invalidated, blocked: [] }),
    });
    await userEvent.click(button("Approve"));
    expect((await screen.findByRole("status")).textContent).toBe(text);
  });
});
