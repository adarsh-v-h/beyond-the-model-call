import { useState } from "react";
import { editAnswer, type SavedAnswer } from "../../api/admin";
import { audienceLine } from "./shared";

export function AnswerCard({ answer, onChanged }: { answer: SavedAnswer; onChanged: () => void }) {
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
      onChanged();
    } catch (error) {
      setFailure((error as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const markCorrect = (
    <button
      type="button"
      className={editing ? "pill pill-secondary pill-small" : "pill pill-small"}
      disabled={busy}
      onClick={() => void change({ is_valid: true })}
    >
      Mark correct
    </button>
  );

  return (
    <article
      className="card card-tight piece stack"
      aria-label={answer.question_text ?? `Answer ${answer.id}`}
    >
      <div className="piece-meta">
        <span className="dots dots-label">
          {answer.reports} {answer.reports === 1 ? "report" : "reports"}
        </span>
        {!answer.is_valid && <span className="badge badge-withdrawn">Hidden</span>}
      </div>
      <p className="match-title">{answer.question_text ?? "No question saved"}</p>
      <p className="soft">{audienceLine(answer)}</p>
      {editing ? (
        <div className="field">
          <label className="label" htmlFor={`answer-${answer.id}`}>
            Answer
          </label>
          <textarea
            id={`answer-${answer.id}`}
            className="input"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </div>
      ) : (
        <p>{answer.answer_text}</p>
      )}
      {failure && (
        <p className="error" role="alert">
          {failure}
        </p>
      )}
      <div className="piece-actions">
        {!editing && markCorrect}
        {editing ? (
          <>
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
          </>
        ) : (
          <button
            type="button"
            className="pill pill-secondary pill-small"
            onClick={() => setEditing(true)}
          >
            Edit
          </button>
        )}
        {editing && markCorrect}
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
    </article>
  );
}
