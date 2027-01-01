import { PENDING } from "./admin-helpers";

export type TestCell = {
  row: number;
  column: number;
  rows: number;
  columns: number;
  text: string;
  read: string | null;
  checked: boolean;
  check: "unsure" | "empty" | "joined" | null;
};

export const cell = (row: number, column: number, text: string, more: Partial<TestCell> = {}): TestCell => ({
  row,
  column,
  rows: 1,
  columns: 1,
  text,
  read: null,
  checked: false,
  check: null,
  ...more,
});

export const block = (id: number, page_no: number, position: number, more: object = {}) => ({
  id,
  page_no,
  position,
  kind: "table",
  title: null as string | null,
  area: null as number[] | null,
  has_image: false,
  to_check: 0,
  table: null as object | null,
  ...more,
});

export const table = (rows: number, columns: number, cells: TestCell[], header_rows = 1) => ({
  header_rows,
  rows,
  columns,
  grid: false,
  cells,
});

export const piece = (id: number, page_no: number, block_id: number | null, text: string) => ({
  ...PENDING.pieces[0]!,
  id,
  page_no,
  block_id,
  text,
});

export const DATES_TEXT =
  "Date: 12-01-2027; Subject code: BCS501; Fee: 500.\nDate: not given; Subject code: BCS503; Fee: 600.";

export const DATES = block(21, 1, 3, {
  title: "Supplementary dates",
  area: [100, 200, 600, 450],
  has_image: true,
  to_check: 3,
  table: table(4, 3, [
    cell(0, 0, "Date"),
    cell(0, 1, "Subject code"),
    cell(0, 2, "Fee"),
    cell(1, 0, "12-01-2027", { rows: 2 }),
    cell(1, 1, "BCS501"),
    cell(1, 2, "500"),
    cell(2, 1, "BC5502", { check: "unsure" }),
    cell(2, 2, "", { check: "empty" }),
    cell(3, 0, "", { check: "empty" }),
    cell(3, 1, "BCS503"),
    cell(3, 2, "600", { read: "500", checked: true }),
  ]),
});

export const CHART = block(22, 1, 4, {
  kind: "chart",
  area: [50, 500, 550, 700],
  has_image: true,
  table: table(2, 2, [cell(0, 0, "Category"), cell(0, 1, "Value"), cell(1, 0, "CSE"), cell(1, 1, "82")]),
});

export const PICTURE = block(23, 2, 0, { kind: "image", title: "Where to upload", has_image: true });

export const TIMETABLE = block(24, 2, 1, {
  title: "Exam timetable",
  area: [60, 115, 940, 375],
  to_check: 2,
  table: table(4, 3, [
    cell(0, 0, "Date"),
    cell(0, 1, "Time"),
    cell(0, 2, "Code"),
    cell(1, 0, "13-01-2027", { rows: 3, check: "joined" }),
    cell(1, 1, "9.30 am", { rows: 2, check: "joined" }),
    cell(3, 1, "2.00 pm"),
    cell(1, 2, "BCS504"),
    cell(2, 2, "BCS505"),
    cell(3, 2, "BCS506"),
  ]),
});

export const TABLES = {
  ...PENDING,
  pieces: [
    piece(31, 1, null, "Carry your hall ticket."),
    piece(32, 1, 21, DATES_TEXT),
    piece(33, 1, 22, "CSE: 82."),
    piece(34, 2, 24, "13-01-2027, 9.30 am: BCS504."),
    piece(35, 2, null, "All exams are in the main block."),
  ],
  blocks: [DATES, CHART, PICTURE, TIMETABLE],
};

type AnyBlock = ReturnType<typeof block>;

export const withCells = (from: AnyBlock, cells: TestCell[], rows = 4, columns = 3, header_rows = 1) => ({
  ...from,
  to_check: cells.filter((one) => one.check).length,
  table: table(rows, columns, cells, header_rows),
});

export const changed = (from: AnyBlock, row: number, column: number, more: Partial<TestCell>) => {
  const old = from.table as ReturnType<typeof table>;
  const cells = old.cells.map((one) => (one.row === row && one.column === column ? { ...one, ...more } : one));
  return withCells(from, cells, old.rows, old.columns, old.header_rows);
};

export const approvedTables = (blocks: AnyBlock[] = TABLES.blocks) => ({
  ...TABLES,
  status: "approved",
  blocks,
  pieces: TABLES.pieces.map((one) => ({ ...one, status: "approved" })),
});
