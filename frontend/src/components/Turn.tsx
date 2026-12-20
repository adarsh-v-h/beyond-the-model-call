import { AlertCircle, Check, FileText, Flag, Info } from "lucide-react";
import { useState } from "react";
import { Waiting } from "./Waiting";
import { audienceLine } from "./audience";
import { ApiError, reportAnswer, type Profile, type Source } from "../api/client";

export type Answer =
  | { status: "streaming"; text: string }
  | { status: "done"; text: string; sources: Source[]; answerId: number | null }
  | { status: "fallback"; message: string; error: boolean; sendable: boolean }
  | { status: "reaction" };

export type TurnData = { id: number; question: string; profile: Profile; answer: Answer };

export const FAILED = "Something went wrong. Try again.";

export function failedAnswer(error: unknown): Answer {
  const refused =
    error instanceof ApiError && error.fromServer && error.status >= 400 && error.status < 500;
  return { status: "fallback", message: refused ? error.message : FAILED, error: true, sendable: false };
}

function sourceLine(sources: Source[]): string {
  const parts = sources.map(
    (source) =>
      source.title +
      (source.sample ? " (Sample)" : "") +
      (source.page_no === null ? "" : `, page ${source.page_no}`),
  );
  return `Source: ${parts.join("; ")}`;
}

function Report({ answerId }: { answerId: number }) {
  const [state, setState] = useState<"idle" | "sending" | "reported" | "failed">("idle");
  const send = () => {
    setState("sending");
    reportAnswer(answerId).then(
      () => setState("reported"),
      () => setState("failed"),
    );
  };
  if (state === "reported") {
    return (
      <span className="report-done">
        <Check aria-hidden="true" />
        <span>Reported</span>
      </span>
    );
  }
  return (
    <>
      <button
        type="button"
        className="quiet-button"
        disabled={state === "sending"}
        onClick={send}
      >
        <Flag aria-hidden="true" />
        Wrong answer?
      </button>
      {state === "failed" && <p className="error report-failed">Not reported. Try again.</p>}
    </>
  );
}

function AnswerView({ answer }: { answer: Answer }) {
  if (answer.status === "reaction") {
    return null;
  }
  if (answer.status === "fallback") {
    return (
      <div className={answer.error ? "msg msg-fallback msg-error" : "msg msg-fallback"}>
        {answer.error ? <AlertCircle aria-hidden="true" /> : <Info aria-hidden="true" />}
        <p>{answer.message}</p>
      </div>
    );
  }
  return (
    <div className="msg msg-answer">
      <p>
        {answer.text}
        {answer.status === "streaming" &&
          (answer.text ? (
            <span className="caret" aria-hidden="true" />
          ) : (
            <Waiting />
          ))}
      </p>
      {answer.status === "done" && (answer.sources.length > 0 || answer.answerId !== null) && (
        <div className="msg-source">
          {answer.sources.length > 0 && (
            <>
              <FileText aria-hidden="true" />
              <span className="msg-source-text">{sourceLine(answer.sources)}</span>
            </>
          )}
          {answer.answerId !== null && <Report answerId={answer.answerId} />}
        </div>
      )}
    </div>
  );
}

export function Turn({ turn, previous }: { turn: TurnData; previous?: Profile }) {
  const { scheme, semester, branch } = turn.profile;
  const changed =
    previous !== undefined &&
    (previous.scheme !== scheme || previous.semester !== semester || previous.branch !== branch);
  return (
    <>
      <div className="msg msg-student">
        <p>{turn.question}</p>
        {changed && <p className="msg-note">{audienceLine(turn.profile)}</p>}
        {turn.answer.status === "reaction" && (
          <span className="msg-reaction" role="img" aria-label="Thumbs up">
            {"\u{1F44D}"}
          </span>
        )}
      </div>
      <AnswerView answer={turn.answer} />
    </>
  );
}
