import { useEffect, useState } from "react";
import { editBlock, type Block, type Cell, type CellEdit, type Piece } from "../../api/admin";
import { blockDomId, cellDomId } from "./blocks";

export const CELL_FIELD_ID = "cell-text";

type Open = { blockId: number; row: number; column: number; draft: string };
type Source = "editor" | "joined";

export function useCellEditing(onSaved: (reply: { block: Block; pieces: Piece[] }) => void) {
  const [open, setOpen] = useState<Open | null>(null);
  const [running, setRunning] = useState(false);
  const [failure, setFailure] = useState<{ blockId: number; from: Source; text: string } | null>(
    null,
  );
  const [focus, setFocus] = useState<{ id: string } | null>(null);

  useEffect(() => {
    if (focus) document.getElementById(focus.id)?.focus();
  }, [focus]);

  const close = () => {
    setOpen(null);
    setFailure(null);
  };

  return {
    open,
    running,
    failureOf: (blockId: number, from: Source) =>
      failure?.blockId === blockId && failure.from === from ? failure.text : null,
    close,
    openCell: (blockId: number, { row, column, text }: Cell) => {
      if (open?.blockId === blockId && open.row === row && open.column === column) {
        setFocus({ id: CELL_FIELD_ID });
        return;
      }
      setOpen({ blockId, row, column, draft: text });
      setFailure(null);
    },
    type: (draft: string) => setOpen((current) => current && { ...current, draft }),
    cancel: () => {
      if (!open) return;
      close();
      setFocus({ id: cellDomId(open.blockId, open) });
    },
    send: async (blockId: number, edits: CellEdit[], from: Source) => {
      if (running) return;
      setRunning(true);
      setFailure(null);
      try {
        onSaved(await editBlock(blockId, edits));
        if (from === "editor") setOpen(null);
        setFocus({ id: from === "editor" ? cellDomId(blockId, edits[0]) : blockDomId(blockId) });
      } catch (error) {
        setFailure({ blockId, from, text: (error as Error).message });
        if (from === "editor") setFocus({ id: CELL_FIELD_ID });
      }
      setRunning(false);
    },
  };
}

export type CellEditing = ReturnType<typeof useCellEditing>;
