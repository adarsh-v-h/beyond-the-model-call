import { ChevronRight } from "lucide-react";
import { useRef, useState } from "react";
import { editPiece, type Action, type Match, type Piece, type PieceChanges } from "../../api/admin";
import type { Options } from "../../api/client";
import { audienceLine } from "../audience";
import { FieldError, SelectField, type Choice } from "../fields";
import {
  StatusBadge,
  branchChoices,
  categoryChoices,
  schemeChoices,
  semesterChoices,
} from "./shared";

type ActionName = Action["action"];
export type ActionChoice = { action: ActionName | null; targetId: number | null };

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

export const takesTarget = (action: ActionName | null) => action === "replace" || action === "update";

export const needsTarget = (choice: ActionChoice) =>
  takesTarget(choice.action) && choice.targetId === null;

const NEAR_IDENTICAL_PERCENT = 90;

const similarityPercent = (match: Match) => Math.round(match.similarity * 100);

export const startChoice = (piece: Piece): ActionChoice => ({
  action: piece.matches.some((match) => similarityPercent(match) >= NEAR_IDENTICAL_PERCENT)
    ? null
    : "add",
  targetId: null,
});

export const needsFix = (piece: Piece, draft: PieceChanges, choice: ActionChoice) =>
  choice.action !== "skip" &&
  (hasNullLabel(piece) || isDirty(draft) || choice.action === null || needsTarget(choice));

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
              <p className="soft match-similar">{similarityPercent(match)}% similar</p>
            </div>
            <p className="match-text">{match.text}</p>
          </li>
        );
      })}
    </ul>
  );
}

function SearchText({ text }: { text: string }) {
  return (
    <details className="search-text">
      <summary>
        <ChevronRight aria-hidden="true" />
        Text for search
      </summary>
      <p>{text}</p>
    </details>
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
  inBlock,
}: {
  index: number;
  piece: Piece;
  inBlock: boolean;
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
  const article = useRef<HTMLElement>(null);
  const dirty = isDirty(draft);
  const value = (key: keyof PieceChanges) => draft[key] ?? piece[key] ?? "";
  const set = (key: keyof PieceChanges, next: string) => {
    const rest = { ...draft };
    if (next === (piece[key] ?? "")) delete rest[key];
    else rest[key] = next;
    onDraft(rest);
  };
  const id = `piece-${piece.id}`;
  const fields: { key: (typeof KEYS)[number]; label: string; choices: Choice[] }[] = [
    { key: "scheme", label: "Scheme", choices: schemeChoices(options) },
    { key: "semester", label: "Semester", choices: semesterChoices(options) },
    { key: "branch", label: "Branch", choices: branchChoices(options) },
    { key: "category", label: "Category", choices: categoryChoices(options) },
  ];
  const help = ACTIONS.find((item) => item.value === choice.action)?.help;

  const save = async () => {
    setSaving(true);
    setFailure("");
    try {
      onSaved(await editPiece(piece.id, draft));
      article.current?.focus();
    } catch (error) {
      setFailure((error as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const choose = (action: ActionName) =>
    onChoice({
      action,
      targetId: takesTarget(action) ? (choice.targetId ?? piece.matches[0]?.id ?? null) : null,
    });

  return (
    <article
      ref={article}
      id={id}
      tabIndex={-1}
      className="card card-tight piece stack"
      aria-label={`Piece ${index}`}
      onFocus={onActivate}
      onClick={onActivate}
    >
      {(!inBlock || dirty) && (
        <div className="piece-meta">
          {!inBlock && piece.page_no !== null && (
            <span className="soft">Page {piece.page_no}</span>
          )}
          {dirty && <span className="soft">Not saved</span>}
        </div>
      )}
      {inBlock ? (
        <SearchText text={piece.text} />
      ) : (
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
      )}
      <div className="field-row">
        {fields.map(({ key, label, choices }) => (
          <SelectField
            key={key}
            id={`${id}-${key}`}
            label={label}
            value={value(key)}
            choices={choices}
            placeholder={piece[key] === null ? "Pick" : undefined}
            error={piece[key] === null ? `Pick a ${label.toLowerCase()}` : undefined}
            onChange={(next) => set(key, next)}
          />
        ))}
      </div>
      {dirty && (
        <div className="piece-actions">
          <button
            type="button"
            className="pill pill-secondary pill-small"
            disabled={saving}
            onClick={() => void save()}
          >
            Save changes
          </button>
        </div>
      )}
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
              disabled={takesTarget(item.value) && piece.matches.length === 0}
              onChange={() => choose(item.value)}
            />
            {item.label}
          </label>
        ))}
      </fieldset>
      {choice.action === null ? (
        <div className="field">
          <FieldError id={`${id}-help`}>Pick an action</FieldError>
        </div>
      ) : (
        <p className="hint" id={`${id}-help`}>
          {help}
        </p>
      )}
      {piece.matches.length > 0 && (
        <Matches
          piece={piece}
          pickable={takesTarget(choice.action)}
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
  onActivate,
  inBlock,
}: {
  index: number;
  piece: Piece;
  documentStatus: string;
  onActivate: () => void;
  inBlock: boolean;
}) {
  return (
    <article
      className="card card-tight piece stack"
      aria-label={`Piece ${index}`}
      onFocus={onActivate}
      onClick={onActivate}
    >
      {(!inBlock || piece.status !== documentStatus) && (
        <div className="piece-meta">
          {!inBlock && piece.page_no !== null && (
            <span className="soft">Page {piece.page_no}</span>
          )}
          {piece.status !== documentStatus && <StatusBadge status={piece.status} />}
        </div>
      )}
      {inBlock ? <SearchText text={piece.text} /> : <p>{piece.text}</p>}
      {piece.scheme !== null && piece.semester !== null && piece.branch !== null && (
        <p className="soft">
          {audienceLine({ scheme: piece.scheme, semester: piece.semester, branch: piece.branch })}
        </p>
      )}
      {piece.category && <p className="soft">{piece.category}</p>}
    </article>
  );
}
