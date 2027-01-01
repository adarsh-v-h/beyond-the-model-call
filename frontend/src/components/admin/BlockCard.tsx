import { AlertCircle, ChartColumn, Check, Image, Table2 } from "lucide-react";
import type { ReactNode } from "react";
import { blockImageUrl, type Block } from "../../api/admin";
import { BlockTable } from "./BlockTable";
import { CellEditor } from "./CellEditor";
import { blockDomId, checkSummary, joinedEdits, type BlockItem } from "./blocks";
import type { CellEditing } from "./useCellEditing";

const ICONS = { table: Table2, chart: ChartColumn, image: Image };

function State({ block }: { block: Block }) {
  if (block.kind === "image") return <p className="todo todo-done">Not read</p>;
  const summary = checkSummary(block);
  return summary ? (
    <p className="todo">
      <AlertCircle aria-hidden="true" />
      {summary}
    </p>
  ) : (
    <p className="todo todo-done">
      <Check aria-hidden="true" />
      Nothing to check
    </p>
  );
}

export function BlockCard({
  item: { block, label, name },
  pending,
  editing,
  onActivate,
  children,
}: {
  item: BlockItem;
  pending: boolean;
  editing: CellEditing;
  onActivate: () => void;
  children: ReactNode;
}) {
  const Icon = ICONS[block.kind];
  const { open } = editing;
  const cell =
    open?.blockId === block.id
      ? block.table?.cells.find(({ row, column }) => row === open.row && column === open.column)
      : undefined;
  const joined = joinedEdits(block);
  const failure = editing.failureOf(block.id, "joined");

  return (
    <article
      id={blockDomId(block.id)}
      tabIndex={-1}
      className="card card-tight block stack"
      aria-label={label}
      onFocus={onActivate}
      onClick={onActivate}
    >
      <div className="block-head">
        <h2 className="block-title">
          <Icon aria-hidden="true" />
          <span>{name}</span>
        </h2>
        <State block={block} />
      </div>
      {block.has_image && (
        <div className="crop">
          <img src={blockImageUrl(block.id)} alt={`${label} cut from page ${block.page_no}`} />
        </div>
      )}
      {block.table && (
        <BlockTable
          blockId={block.id}
          name={name}
          table={block.table}
          pending={pending}
          editing={editing}
        />
      )}
      {pending && block.table && open && cell && (
        <CellEditor
          key={`${cell.row}-${cell.column}`}
          blockId={block.id}
          table={block.table}
          cell={cell}
          draft={open.draft}
          editing={editing}
        />
      )}
      {pending && joined.length > 0 && (
        <div className="piece-actions">
          <button
            type="button"
            className="pill pill-secondary pill-small"
            disabled={editing.running}
            onClick={() => void editing.send(block.id, joined, "joined")}
          >
            Joined cells are right
          </button>
        </div>
      )}
      {failure && (
        <p className="error" role="alert">
          {failure}
        </p>
      )}
      {children}
    </article>
  );
}
