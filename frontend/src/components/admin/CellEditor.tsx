import { useEffect, useRef } from "react";
import type { BlockTable, Cell, CellEdit } from "../../api/admin";
import { cellName, splitEdits } from "./blocks";
import { CELL_FIELD_ID, type CellEditing } from "./useCellEditing";

const FAILURE_ID = `${CELL_FIELD_ID}-failure`;

export function CellEditor({
  blockId,
  table,
  cell,
  draft,
  editing,
}: {
  blockId: number;
  table: BlockTable;
  cell: Cell;
  draft: string;
  editing: CellEditing;
}) {
  const form = useRef<HTMLFormElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const { running } = editing;
  const locked = running || draft !== cell.text;
  const failure = editing.failureOf(blockId, "editor");
  const { row, column } = cell;
  const places = cell.rows * cell.columns;
  const send = (edits: CellEdit[]) => void editing.send(blockId, edits, "editor");
  const right = () => send([{ row, column, checked: true }]);

  useEffect(() => {
    input.current?.focus({ preventScroll: true });
    form.current?.scrollIntoView({ block: "nearest" });
  }, []);

  return (
    <form
      ref={form}
      className="editor stack"
      onSubmit={(event) => {
        event.preventDefault();
        send([{ row, column, text: draft }]);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && !running) {
          event.preventDefault();
          editing.cancel();
        }
      }}
    >
      <div className="field">
        <label className="label" htmlFor={CELL_FIELD_ID}>
          {cellName(table, cell)}
        </label>
        <input
          ref={input}
          id={CELL_FIELD_ID}
          className="input"
          maxLength={500}
          autoComplete="off"
          value={draft}
          aria-describedby={failure ? FAILURE_ID : undefined}
          onChange={(event) => editing.type(event.target.value)}
        />
        {failure && (
          <p className="error" id={FAILURE_ID} role="alert">
            {failure}
          </p>
        )}
      </div>
      <div className="piece-actions">
        <button type="submit" className="pill pill-small" disabled={running}>
          Save
        </button>
        {cell.text === "" && !cell.checked && (
          <button
            type="button"
            className="pill pill-secondary pill-small"
            disabled={locked}
            onClick={right}
          >
            Blank in the document
          </button>
        )}
        {cell.text !== "" && cell.check !== null && (
          <button
            type="button"
            className="pill pill-secondary pill-small"
            disabled={locked}
            onClick={right}
          >
            This is right
          </button>
        )}
        <button
          type="button"
          className="pill pill-quiet pill-small"
          disabled={running}
          onClick={editing.cancel}
        >
          Cancel
        </button>
      </div>
      {places > 1 && (
        <div className="split-actions">
          <p className="hint">Not one cell on the page?</p>
          <div className="piece-actions">
            {cell.text !== "" && (
              <button
                type="button"
                className="pill pill-secondary pill-small"
                disabled={locked}
                onClick={() => send(splitEdits(cell, true))}
              >
                Split into {places} and keep the value
              </button>
            )}
            <button
              type="button"
              className="pill pill-secondary pill-small"
              disabled={locked}
              onClick={() => send(splitEdits(cell, false))}
            >
              {cell.text === "" ? `Split into ${places}` : `Split into ${places} and empty the rest`}
            </button>
          </div>
        </div>
      )}
    </form>
  );
}
