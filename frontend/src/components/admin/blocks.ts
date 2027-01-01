import type { Block, BlockTable, Cell, CellEdit, Check, DocumentDetail, Piece } from "../../api/admin";

export type NumberedPiece = { piece: Piece; number: number };
export type BlockItem = { block: Block; label: string; name: string; pieces: NumberedPiece[] };
export type Item = BlockItem | NumberedPiece;

const KIND_NAMES = { table: "Table", chart: "Chart", image: "Picture" };

export const blockDomId = (blockId: number) => `block-${blockId}`;

export const cellDomId = (blockId: number, cell: { row: number; column: number }) =>
  `cell-${blockId}-${cell.row}-${cell.column}`;

export const plural = (count: number, one: string, many: string) =>
  `${count} ${count === 1 ? one : many}`;

export function orderItems({ blocks, pieces }: DocumentDetail): Item[] {
  const blockIds = new Set<number | null>(blocks.map((block) => block.id));
  const loose = pieces.filter((piece) => !blockIds.has(piece.block_id));
  const pages = [
    ...new Set([...loose.map((piece) => piece.page_no ?? 0), ...blocks.map((b) => b.page_no)]),
  ].sort((a, b) => a - b);
  const ordered: (Piece | Block)[] =
    blocks.length === 0
      ? loose
      : pages.flatMap((page) => [
          ...loose.filter((piece) => (piece.page_no ?? 0) === page),
          ...blocks
            .filter((block) => block.page_no === page)
            .sort((a, b) => a.position - b.position),
        ]);
  const ofKind = { table: 0, chart: 0, image: 0 };
  let number = 0;
  const numbered = (piece: Piece) => ({ piece, number: ++number });
  return ordered.map((entry) => {
    if (!("kind" in entry)) return numbered(entry);
    const kind = KIND_NAMES[entry.kind];
    const plain = `${kind} ${++ofKind[entry.kind]}`;
    return {
      block: entry,
      label: entry.title ? `${kind}: ${entry.title}` : plain,
      name: entry.title || plain,
      pieces: pieces.filter((piece) => piece.block_id === entry.id).map(numbered),
    };
  });
}

export const firstPage = (items: Item[]) => {
  const [first] = items;
  if (!first) return 1;
  return ("block" in first ? first.block.page_no : first.piece.page_no) ?? 1;
};

const cellsOf = (block: Block) => block.table?.cells ?? [];

const countCheck = (block: Block, check: Check) =>
  cellsOf(block).filter((cell) => cell.check === check).length;

export const checkSummary = (block: Block) =>
  (
    [
      [countCheck(block, "empty"), "empty cell", "empty cells"],
      [countCheck(block, "joined"), "joined cell to check", "joined cells to check"],
      [countCheck(block, "unsure"), "cell to compare", "cells to compare"],
    ] as const
  )
    .filter(([count]) => count > 0)
    .map(([count, one, many]) => plural(count, one, many))
    .join(", ");

const byPlace = (a: Cell, b: Cell) => a.row - b.row || a.column - b.column;

export const cellsToCheck = (items: Item[]) =>
  items.flatMap((item) =>
    "block" in item
      ? cellsOf(item.block)
          .filter((cell) => cell.check !== null)
          .sort(byPlace)
          .map((cell) => cellDomId(item.block.id, cell))
      : [],
  );

export const joinedEdits = (block: Block): CellEdit[] =>
  cellsOf(block)
    .filter((cell) => cell.check === "joined")
    .sort(byPlace)
    .map(({ row, column }) => ({ row, column, checked: true }));

export const emptyCellCount = (blocks: Block[]) =>
  blocks.reduce(
    (total, block) =>
      total +
      cellsOf(block).filter(
        (cell) =>
          cell.row >= (block.table?.header_rows ?? 0) &&
          (cell.check === "empty" || (cell.text === "" && cell.checked)),
      ).length,
    0,
  );

export const coversText = ({ rows, columns }: Cell) =>
  [rows > 1 && `${rows} rows`, columns > 1 && `${columns} columns`].filter(Boolean).join(" and ");

export function cellName(table: BlockTable, cell: Cell) {
  if (cell.row < table.header_rows) return `Heading, column ${cell.column + 1}`;
  const headers = table.cells
    .filter(
      (header) =>
        header.row < table.header_rows &&
        header.column <= cell.column &&
        cell.column < header.column + header.columns &&
        header.text !== "",
    )
    .sort(byPlace)
    .map((header) => header.text);
  const column = [...new Set(headers)].join(", ") || `Column ${cell.column + 1}`;
  return `${column}, row ${cell.row - table.header_rows + 1}`;
}

export function splitEdits({ row, column, rows, columns, text }: Cell, keep: boolean): CellEdit[] {
  const split: CellEdit = { row, column, split: true };
  if (!keep) return [split];
  const places = Array.from({ length: rows }, (_, down) =>
    Array.from({ length: columns }, (_, across) => ({
      row: row + down,
      column: column + across,
      text,
    })),
  ).flat();
  return [split, ...places.slice(1)];
}
