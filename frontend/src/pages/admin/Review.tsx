import { useEffect, useState } from "react";
import { useParams } from "react-router";
import {
  approveDocument,
  getDocument,
  pageUrl,
  restoreDocument,
  withdrawDocument,
  type Action,
  type ApproveResult,
  type Block,
  type DocumentDetail,
  type Piece,
  type PieceChanges,
} from "../../api/admin";
import {
  PieceCard,
  ReadOnlyPiece,
  needsFix,
  startChoice,
  takesTarget,
  type ActionChoice,
} from "../../components/admin/PieceCard";
import { BlockCard } from "../../components/admin/BlockCard";
import {
  cellsToCheck,
  emptyCellCount,
  firstPage,
  orderItems,
  plural,
  type NumberedPiece,
} from "../../components/admin/blocks";
import { CELL_FIELD_ID, useCellEditing } from "../../components/admin/useCellEditing";
import { Waiting } from "../../components/Waiting";
import { AdminPage, StatusBadge, dateInWords } from "../../components/admin/shared";
import { ChoicesError } from "../../components/ChoicesError";
import { useOptions } from "../../components/options";

const isPending = (piece: Piece) => piece.status === "pending";

const updatedCount = (result: ApproveResult) =>
  new Set([...result.invalidated, ...result.blocked]).size;

const approvedNotice = (cleared: number, empty: number) =>
  [
    "Approved.",
    cleared > 0 && `${plural(cleared, "saved answer", "saved answers")} cleared.`,
    empty > 0 &&
      `${plural(empty, "empty cell", "empty cells")}. Students who ask about ${
        empty === 1 ? "it" : "them"
      } are sent to the exam section.`,
  ]
    .filter(Boolean)
    .join(" ");

function BarLink({ target, children }: { target: string; children: string }) {
  return (
    <p className="hint">
      <a
        href={`#${target}`}
        onClick={(event) => {
          event.preventDefault();
          document.getElementById(target)?.focus();
        }}
      >
        {children}
      </a>
    </p>
  );
}

export function Review() {
  const id = Number(useParams().id);
  const { options, failed } = useOptions();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [loadError, setLoadError] = useState("");
  const [page, setPage] = useState<number | null>(null);
  const [drafts, setDrafts] = useState<Record<number, PieceChanges>>({});
  const [choices, setChoices] = useState<Record<number, ActionChoice>>({});
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  const [reloadFailed, setReloadFailed] = useState(false);
  const [activeBlock, setActiveBlock] = useState<number | null>(null);

  const replaceBlock = ({ block, pieces }: { block: Block; pieces: Piece[] }) =>
    setDoc((current) => {
      if (!current) return current;
      const first = current.pieces.findIndex((piece) => piece.block_id === block.id);
      const others = current.pieces.filter((piece) => piece.block_id !== block.id);
      others.splice(first < 0 ? others.length : first, 0, ...pieces);
      return {
        ...current,
        pieces: others,
        blocks: current.blocks.map((old) => (old.id === block.id ? block : old)),
      };
    });
  const editing = useCellEditing(replaceBlock);

  useEffect(() => {
    getDocument(id).then(setDoc, (error: Error) => setLoadError(error.message));
  }, [id]);

  if (loadError) {
    return (
      <AdminPage>
        <p className="error" role="alert">
          {loadError}
        </p>
      </AdminPage>
    );
  }
  if (!doc) {
    return (
      <AdminPage>
        <Waiting />
      </AdminPage>
    );
  }

  const items = orderItems(doc);
  const shown = page ?? firstPage(items);
  const choiceOf = (piece: Piece) => choices[piece.id] ?? startChoice(piece);
  const toFix = items
    .flatMap((item) => ("block" in item ? item.pieces : [item]))
    .map(({ piece }) => piece)
    .filter(isPending)
    .filter((piece) => needsFix(piece, drafts[piece.id] ?? {}, choiceOf(piece)));
  const blocked = toFix.length > 0;
  const toCheck = cellsToCheck(items);
  const { open } = editing;
  const openText = doc.blocks
    .find((block) => block.id === open?.blockId)
    ?.table?.cells.find((cell) => cell.row === open?.row && cell.column === open.column)?.text;
  const unsaved = open !== null && openText !== undefined && open.draft !== openText;
  const marked = doc.blocks.find((block) => block.id === activeBlock && block.page_no === shown);

  const showPiece = (piece: Piece) => {
    setActiveBlock(null);
    if (piece.page_no !== null) setPage(piece.page_no);
  };

  const replacePiece = (saved: Piece) => {
    setDoc(
      (current) =>
        current && {
          ...current,
          pieces: current.pieces.map((piece) => (piece.id === saved.id ? saved : piece)),
        },
    );
    setDrafts((all) => ({ ...all, [saved.id]: {} }));
  };

  const run = async (work: () => Promise<string>) => {
    setBusy(true);
    setFailure("");
    setNotice("");
    try {
      setNotice(await work());
    } catch (error) {
      setFailure((error as Error).message);
      setBusy(false);
      setConfirming(false);
      return;
    }
    try {
      setDoc(await getDocument(id));
    } catch {
      setReloadFailed(true);
    }
    setBusy(false);
    setConfirming(false);
  };

  const approve = () =>
    run(async () => {
      const actions = doc.pieces.filter(isPending).flatMap((piece): Action[] => {
        const { action, targetId } = choiceOf(piece);
        if (action === null) return [];
        return targetId !== null && takesTarget(action)
          ? [{ chunk_id: piece.id, action, target_id: targetId }]
          : [{ chunk_id: piece.id, action }];
      });
      const result = await approveDocument(id, actions);
      editing.close();
      return approvedNotice(updatedCount(result), emptyCellCount(doc.blocks));
    });

  const restore = () =>
    run(async () => {
      await restoreDocument(id);
      setDrafts({});
      setChoices({});
      return "Back in review. Approve it again to use it.";
    });

  const withdraw = () =>
    run(async () => {
      await withdrawDocument(id);
      return "Withdrawn.";
    });

  const pending = doc.status === "pending";
  const canApprove = pending && !reloadFailed;
  const canWithdraw = doc.status === "approved" && !reloadFailed;
  const canRestore = doc.status === "withdrawn" && !reloadFailed;

  const pieceCard = ({ piece, number }: NumberedPiece, inBlock: boolean) =>
    pending && isPending(piece) ? (
      <PieceCard
        key={piece.id}
        index={number}
        piece={piece}
        inBlock={inBlock}
        options={options}
        draft={drafts[piece.id] ?? {}}
        choice={choiceOf(piece)}
        onDraft={(draft) => setDrafts((all) => ({ ...all, [piece.id]: draft }))}
        onChoice={(choice) => setChoices((all) => ({ ...all, [piece.id]: choice }))}
        onSaved={replacePiece}
        onActivate={() => showPiece(piece)}
      />
    ) : (
      <ReadOnlyPiece
        key={piece.id}
        index={number}
        piece={piece}
        inBlock={inBlock}
        documentStatus={doc.status}
        onActivate={() => showPiece(piece)}
      />
    );

  return (
    <AdminPage title={doc.title}>
      <header className="stack admin-head">
        <h1>{doc.title}</h1>
        <div className="piece-meta">
          <span className="soft">Issued {dateInWords(doc.issued_on)}</span>
          <StatusBadge status={doc.status} />
        </div>
      </header>
      <div className="split">
        <div className="split-sticky stack">
          {doc.pages > 0 && (
            <>
              <fieldset className="page-picker">
                <legend className="label">Page</legend>
                <div className="segmented">
                  {Array.from({ length: doc.pages }, (_, i) => i + 1).map((n) => (
                    <label key={n}>
                      <input
                        type="radio"
                        className="visually-hidden"
                        name="page"
                        value={n}
                        checked={shown === n}
                        onChange={() => {
                          setPage(n);
                          setActiveBlock(null);
                        }}
                      />
                      {n}
                    </label>
                  ))}
                </div>
              </fieldset>
              <div className="frame sheet">
                <img src={pageUrl(id, shown)} alt={`Page ${shown} of ${doc.title}`} />
                {marked?.area && (
                  <div
                    className="page-mark"
                    aria-hidden="true"
                    style={{
                      left: `${marked.area[0] / 10}%`,
                      top: `${marked.area[1] / 10}%`,
                      width: `${(marked.area[2] - marked.area[0]) / 10}%`,
                      height: `${(marked.area[3] - marked.area[1]) / 10}%`,
                    }}
                  />
                )}
              </div>
            </>
          )}
        </div>
        <div className="stack">
          {failed && <ChoicesError />}
          {items.map((item) =>
            "block" in item ? (
              <BlockCard
                key={`block-${item.block.id}`}
                item={item}
                pending={pending}
                editing={editing}
                onActivate={() => {
                  setActiveBlock(item.block.id);
                  setPage(item.block.page_no);
                }}
              >
                {item.pieces.map((piece) => pieceCard(piece, true))}
              </BlockCard>
            ) : (
              pieceCard(item, false)
            ),
          )}
        </div>
      </div>
      {(canApprove || canWithdraw || canRestore || notice || reloadFailed || failure) && (
        <div className="approve-bar">
          <div className="approve-bar-text">
            {canApprove && blocked && (
              <BarLink target={`piece-${toFix[0].id}`}>
                {`${plural(toFix.length, "piece", "pieces")} to fix`}
              </BarLink>
            )}
            {canApprove && toCheck.length > 0 && (
              <BarLink target={toCheck[0]}>
                {`${plural(toCheck.length, "cell", "cells")} to check`}
              </BarLink>
            )}
            {canApprove && unsaved && <BarLink target={CELL_FIELD_ID}>1 cell not saved</BarLink>}
            {canWithdraw && confirming && (
              <p>Students will stop getting answers from this document.</p>
            )}
            {notice && <p role="status">{notice}</p>}
            {reloadFailed && (
              <p className="error" role="alert">
                Could not load the new state. Reload the page.
              </p>
            )}
            {failure && (
              <p className="error" role="alert">
                {failure}
              </p>
            )}
          </div>
          <div className="piece-actions">
            {canApprove && (
              <button
                type="button"
                className="pill"
                disabled={blocked || busy || unsaved || editing.running}
                onClick={() => void approve()}
              >
                Approve
              </button>
            )}
            {canWithdraw && confirming && (
              <>
                <button
                  type="button"
                  className="pill"
                  disabled={busy}
                  onClick={() => void withdraw()}
                >
                  Withdraw document
                </button>
                <button
                  type="button"
                  className="pill pill-quiet"
                  disabled={busy}
                  onClick={() => setConfirming(false)}
                >
                  Cancel
                </button>
              </>
            )}
            {canWithdraw && !confirming && (
              <button
                type="button"
                className="pill pill-secondary"
                disabled={busy}
                onClick={() => {
                  setNotice("");
                  setConfirming(true);
                }}
              >
                Withdraw
              </button>
            )}
            {canRestore && (
              <button type="button" className="pill" disabled={busy} onClick={() => void restore()}>
                Restore
              </button>
            )}
          </div>
        </div>
      )}
    </AdminPage>
  );
}
