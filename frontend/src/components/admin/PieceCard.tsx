import { useState } from "react";
import { editPiece, type Action, type Match, type Piece, type PieceChanges } from "../../api/admin";
import type { Options } from "../../api/client";
import {
  SelectField,
  StatusBadge,
  audienceLine,
  branchChoices,
  categoryChoices,
  schemeChoices,
  semesterChoices,
} from "./shared";

export type ActionName = Action["action"];
export type ActionChoice = { action: ActionName; targetId: number | null };

const ACTIONS: { value: ActionName; label: string; help: string }[] = [
  { value: "add", label: "Add", help: "Adds this piece. Older pieces stay." },
  {
    value: "replace",
    label: "Replace",
    help: "The chosen piece stops answering for this audience.",
  },
  {
    value: "update",
    label: "Update",
    help: "Keeps the chosen piece's text and adds this piece's new lines.",
  },
  { value: "skip", label: "Skip", help: "This piece is not used." },
];

const KEYS = ["scheme", "semester", "branch", "category"] as const;

export const isDirty = (draft: PieceChanges) => Object.keys(draft).length > 0;

export const hasNullLabel = (piece: Piece) => KEYS.some((key) => piece[key] === null);

export const needsTarget = (choice: ActionChoice) =>
  (choice.action === "replace" || choice.action === "update") && choice.targetId === null;

function Matches({
  piece,
  pickable,
  targetId,
  onPick,
}: {
  piece: Piece;
  pickable: boolean;
  targetId: number | null;
  onPick: (id: number) => void;
}) {
  return (
    <ul className="match-list" aria-label="Similar approved pieces">
      {piece.matches.map((match: Match) => {
        const heading = (
          <>
            <span className="match-title">{match.document_title}</span>{" "}
            <span className="soft">{audienceLine(match)}</span>
          </>
        );
        return (
          <li key={match.id} className="match">
            <div className="match-head">
              {pickable ? (
                <label className="match-pick">
                  <input
                    type="radio"
                    name={`target-${piece.id}`}
                    checked={targetId === match.id}
                    onChange={() => onPick(match.id)}
                  />
                  <span>{heading}</span>
                </label>
              ) : (
                <p>{heading}</p>
              )}
              <p className="soft match-similar">{Math.round(match.similarity * 100)}% similar</p>
            </div>
            <p className="match-text">{match.text}</p>
          </li>
        );
      })}
    </ul>
  );
}

export function PieceCard({
  index,
  piece,
  options,
  draft,
  choice,
  onDraft,
  onChoice,
  onSaved,
  onActivate,
}: {
  index: number;
  piece: Piece;
  options: Options;
  draft: PieceChanges;
  choice: ActionChoice;
  onDraft: (draft: PieceChanges) => void;
  onChoice: (choice: ActionChoice) => void;
  onSaved: (piece: Piece) => void;
  onActivate: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState("");
  const dirty = isDirty(draft);
  const value = (key: keyof PieceChanges) => draft[key] ?? piece[key] ?? "";
  const set = (key: keyof PieceChanges, next: string) => {
    const rest = { ...draft };
    if (next === (piece[key] ?? "")) delete rest[key];
    else rest[key] = next;
    onDraft(rest);
  };
  const id = `piece-${piece.id}`;
  const help = ACTIONS.find((item) => item.value === choice.action)?.help;

  const save = async () => {
    setSaving(true);
    setFailure("");
    try {
      onSaved(await editPiece(piece.id, draft));
    } catch (error) {
      setFailure((error as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const choose = (action: ActionName) =>
    onChoice({
      action,
      targetId:
        action === "replace" || action === "update"
          ? (choice.targetId ?? piece.matches[0]?.id ?? null)
          : null,
    });

  return (
    <article
      className="card card-tight piece stack"
      aria-label={`Piece ${index}`}
      onFocus={onActivate}
      onClick={onActivate}
    >
      <div className="piece-meta">
        {piece.page_no !== null && <span className="soft">Page {piece.page_no}</span>}
        {dirty && <span className="soft">Not saved</span>}
      </div>
      <div className="field">
        <label className="label" htmlFor={`${id}-text`}>
          Text
        </label>
        <textarea
          id={`${id}-text`}
          className="input"
          value={value("text")}
          onChange={(event) => set("text", event.target.value)}
        />
      </div>
      <div className="field-row">
        <SelectField
          id={`${id}-scheme`}
          label="Scheme"
          value={value("scheme")}
          choices={schemeChoices(options)}
          check={piece.scheme === null}
          onChange={(next) => set("scheme", next)}
        />
        <SelectField
          id={`${id}-semester`}
          label="Semester"
          value={value("semester")}
          choices={semesterChoices(options)}
          check={piece.semester === null}
          onChange={(next) => set("semester", next)}
        />
        <SelectField
          id={`${id}-branch`}
          label="Branch"
          value={value("branch")}
          choices={branchChoices(options)}
          check={piece.branch === null}
          onChange={(next) => set("branch", next)}
        />
        <SelectField
          id={`${id}-category`}
          label="Category"
          value={value("category")}
          choices={categoryChoices(options)}
          check={piece.category === null}
          onChange={(next) => set("category", next)}
        />
      </div>
      <div className="piece-actions">
        <button
          type="button"
          className="pill pill-secondary pill-small"
          disabled={!dirty || saving}
          onClick={() => void save()}
        >
          Save changes
        </button>
      </div>
      {failure && (
        <p className="error" role="alert">
          {failure}
        </p>
      )}
      <fieldset className="segmented" aria-describedby={`${id}-help`}>
        <legend className="visually-hidden">Action</legend>
        {ACTIONS.map((item) => (
          <label key={item.value}>
            <input
              type="radio"
              className="visually-hidden"
              name={`${id}-action`}
              value={item.value}
              checked={choice.action === item.value}
              disabled={
                (item.value === "replace" || item.value === "update") && piece.matches.length === 0
              }
              onChange={() => choose(item.value)}
            />
            {item.label}
          </label>
        ))}
      </fieldset>
      <p className="hint" id={`${id}-help`}>
        {help}
      </p>
      {piece.matches.length > 0 && (
        <Matches
          piece={piece}
          pickable={choice.action === "replace" || choice.action === "update"}
          targetId={choice.targetId}
          onPick={(targetId) => onChoice({ ...choice, targetId })}
        />
      )}
    </article>
  );
}

export function ReadOnlyPiece({
  index,
  piece,
  documentStatus,
}: {
  index: number;
  piece: Piece;
  documentStatus: string;
}) {
  return (
    <article className="card card-tight piece stack" aria-label={`Piece ${index}`}>
      <div className="piece-meta">
        {piece.page_no !== null && <span className="soft">Page {piece.page_no}</span>}
        {piece.status !== documentStatus && <StatusBadge status={piece.status} />}
      </div>
      <p>{piece.text}</p>
      <p className="soft">
        {audienceLine({
          scheme: piece.scheme ?? "",
          semester: piece.semester ?? "",
          branch: piece.branch ?? "",
        })}
      </p>
      {piece.category && <p className="soft">{piece.category}</p>}
    </article>
  );
}
