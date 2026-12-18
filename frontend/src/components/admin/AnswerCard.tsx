import { useState } from "react";
import { editAnswer, type SavedAnswer } from "../../api/admin";
import { audienceInShort } from "./shared";

const NO_QUESTION = "No question saved";
const NO_REASON = "Request failed";

const failureText = (error: unknown) =>
  error instanceof TypeError || (error as Error).message === NO_REASON
    ? "Not saved. Try again."
    : (error as Error).message;

export function AnswerCard({
  answer,
  onChanged,
}: {
  answer: SavedAnswer;
  onChanged: (edited: boolean) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(answer.answer_text);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");

  const change = async (changes: { answer_text?: string; is_valid?: boolean }) => {
    setBusy(true);
    setFailure("");
    try {
      await editAnswer(answer.id, changes);
      setEditing(false);
      onChanged(changes.answer_text !== undefined);
    } catch (error) {
      setFailure(failureText(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="card card-tight answer stack" aria-label={answer.question_text ?? NO_QUESTION}>
      <div className="piece-meta">
        <span className="answer-reports">
          {answer.reports} {answer.reports === 1 ? "report" : "reports"}
        </span>
        {!answer.is_valid && <span className="badge badge-withdrawn">Hidden</span>}
        <span className="soft">{audienceInShort(answer)}</span>
      </div>
      <p className="answer-question" data-missing={answer.question_text === null || undefined}>
        {answer.question_text ?? NO_QUESTION}
      </p>
      {editing ? (
        <textarea
          className="input"
          aria-label="Answer"
          autoFocus
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      ) : (
        <p className="answer-text">{answer.answer_text}</p>
      )}
      {failure && (
        <p className="error" role="alert">
          {failure}
        </p>
      )}
      {editing ? (
        <div className="piece-actions">
          <button
            type="button"
            className="pill pill-small"
            disabled={busy}
            onClick={() => void change({ answer_text: text })}
          >
            Save
          </button>
          <button
            type="button"
            className="pill pill-quiet pill-small"
            onClick={() => {
              setEditing(false);
              setText(answer.answer_text);
            }}
          >
            Cancel
          </button>
        </div>
      ) : (
        <div className="piece-actions">
          <button
            type="button"
            className="pill pill-small"
            disabled={busy}
            onClick={() => void change({ is_valid: true })}
          >
            Mark correct
          </button>
          <button
            type="button"
            className="pill pill-secondary pill-small"
            onClick={() => setEditing(true)}
          >
            Edit
          </button>
          {answer.is_valid && (
            <button
              type="button"
              className="pill pill-quiet pill-small"
              disabled={busy}
              onClick={() => void change({ is_valid: false })}
            >
              Hide
            </button>
          )}
        </div>
      )}
    </article>
  );
}
