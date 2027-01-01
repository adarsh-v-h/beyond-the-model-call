import { AlertCircle } from "lucide-react";
import type { ReactNode } from "react";
import type { BlockTable as Table, Cell } from "../../api/admin";
import { cellDomId, coversText } from "./blocks";
import type { CellEditing } from "./useCellEditing";

function CellContent({ cell }: { cell: Cell }) {
  const covers = coversText(cell);
  let value: ReactNode = <span className="visually-hidden">Empty</span>;
  if (cell.text !== "") value = <span>{cell.text}</span>;
  else if (cell.check === "empty") {
    value = (
      <span className="flag">
        <AlertCircle aria-hidden="true" />
        Empty
      </span>
    );
  } else if (cell.checked) value = <small>Blank in the document</small>;
  return (
    <>
      {value}
      {covers && (
        <small>
          {cell.check === "joined" ? `No line here. Covers ${covers}` : `Covers ${covers}`}
        </small>
      )}
      {cell.check === "unsure" && (
        <small className="flag">
          <AlertCircle aria-hidden="true" />
          Check the spelling
        </small>
      )}
      {cell.read !== null && <small>Edited, was {cell.read || "empty"}</small>}
    </>
  );
}

export function BlockTable({
  blockId,
  name,
  table,
  pending,
  editing,
}: {
  blockId: number;
  name: string;
  table: Table;
  pending: boolean;
  editing: CellEditing;
}) {
  const { open } = editing;
  const covering = (row: number, column: number) =>
    table.cells.find(
      (cell) =>
        cell.row <= row &&
        row < cell.row + cell.rows &&
        cell.column <= column &&
        column < cell.column + cell.columns,
    );
  const renderRow = (row: number) => (
    <tr key={row}>
      {Array.from({ length: table.columns }, (_, column) => {
        const cell = covering(row, column);
        if (!cell) return <td key={column} />;
        if (cell.row !== row || cell.column !== column) return null;
        const header = row < table.header_rows;
        const Tag = header ? "th" : "td";
        const isOpen = open?.blockId === blockId && open.row === row && open.column === column;
        return (
          <Tag
            key={column}
            scope={header ? (cell.columns > 1 ? "colgroup" : "col") : undefined}
            rowSpan={cell.rows > 1 ? cell.rows : undefined}
            colSpan={cell.columns > 1 ? cell.columns : undefined}
            data-check={cell.check ?? undefined}
          >
            {pending ? (
              <button
                type="button"
                id={cellDomId(blockId, cell)}
                className="cell"
                aria-expanded={isOpen}
                disabled={editing.running}
                onClick={() => editing.openCell(blockId, cell)}
              >
                <CellContent cell={cell} />
              </button>
            ) : (
              <div className="cell">
                <CellContent cell={cell} />
              </div>
            )}
          </Tag>
        );
      })}
    </tr>
  );
  const rows = Array.from({ length: table.rows }, (_, row) => row);
  return (
    <div className="read-wrap" role="region" tabIndex={0} aria-label={`${name}, as read`}>
      <table className="read">
        {table.header_rows > 0 && <thead>{rows.slice(0, table.header_rows).map(renderRow)}</thead>}
        <tbody>{rows.slice(table.header_rows).map(renderRow)}</tbody>
      </table>
    </div>
  );
}
