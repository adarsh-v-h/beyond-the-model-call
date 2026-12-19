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
import { Waiting } from "../../components/Waiting";
import { AdminPage, StatusBadge, dateInWords } from "../../components/admin/shared";
import { ChoicesError } from "../../components/ChoicesError";
import { useOptions } from "../../components/options";

const isPending = (piece: Piece) => piece.status === "pending";

const updatedCount = (result: ApproveResult) =>
  new Set([...result.invalidated, ...result.blocked]).size;

const approvedNotice = (count: number) =>
  count === 0
    ? "Approved."
    : `Approved. ${count} saved ${count === 1 ? "answer" : "answers"} cleared.`;

const focusPiece = (id: number) => document.getElementById(`piece-${id}`)?.focus();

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

  const shown = page ?? doc.pieces[0]?.page_no ?? 1;
  const choiceOf = (piece: Piece) => choices[piece.id] ?? startChoice(piece);
  const toFix = doc.pieces
    .filter(isPending)
    .filter((piece) => needsFix(piece, drafts[piece.id] ?? {}, choiceOf(piece)));
  const blocked = toFix.length > 0;

  const replacePiece = (saved: Piece) => {
    setDoc({ ...doc, pieces: doc.pieces.map((piece) => (piece.id === saved.id ? saved : piece)) });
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
      return approvedNotice(updatedCount(result));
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
                        onChange={() => setPage(n)}
                      />
                      {n}
                    </label>
                  ))}
                </div>
              </fieldset>
              <div className="frame">
                <img src={pageUrl(id, shown)} alt={`Page ${shown} of ${doc.title}`} />
              </div>
            </>
          )}
        </div>
        <div className="stack">
          {failed && <ChoicesError />}
          {doc.pieces.map((piece, i) =>
            pending && isPending(piece) ? (
              <PieceCard
                key={piece.id}
                index={i + 1}
                piece={piece}
                options={options}
                draft={drafts[piece.id] ?? {}}
                choice={choiceOf(piece)}
                onDraft={(draft) => setDrafts((all) => ({ ...all, [piece.id]: draft }))}
                onChoice={(choice) => setChoices((all) => ({ ...all, [piece.id]: choice }))}
                onSaved={replacePiece}
                onActivate={() => piece.page_no !== null && setPage(piece.page_no)}
              />
            ) : (
              <ReadOnlyPiece
                key={piece.id}
                index={i + 1}
                piece={piece}
                documentStatus={doc.status}
              />
            ),
          )}
        </div>
      </div>
      {(canApprove || canWithdraw || canRestore || notice || reloadFailed || failure) && (
        <div className="approve-bar">
          <div className="approve-bar-text">
            {canApprove && blocked && (
              <p className="hint">
                <a
                  href={`#piece-${toFix[0].id}`}
                  onClick={(event) => {
                    event.preventDefault();
                    focusPiece(toFix[0].id);
                  }}
                >
                  {toFix.length === 1 ? "1 piece to fix" : `${toFix.length} pieces to fix`}
                </a>
              </p>
            )}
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
                disabled={blocked || busy}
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
