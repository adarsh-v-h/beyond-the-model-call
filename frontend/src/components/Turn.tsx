import { AlertCircle, FileText, Flag } from "lucide-react";
import { useState } from "react";
import { ApiError, reportAnswer, type Profile, type Source } from "../api/client";

export type Answer =
  | { status: "streaming"; text: string }
  | { status: "done"; text: string; sources: Source[]; answerId: number | null }
  | { status: "fallback"; message: string };

export type TurnData = { id: number; question: string; profile: Profile; answer: Answer };

export const FAILED = "Something went wrong. Please try again.";

export function failedAnswer(error: unknown): Answer {
  const refused =
    error instanceof ApiError && error.fromServer && error.status >= 400 && error.status < 500;
  return { status: "fallback", message: refused ? error.message : FAILED };
}

function sourceLine(sources: Source[]): string {
  const parts = sources.map(
    (source) => source.title + (source.page_no === null ? "" : `, page ${source.page_no}`),
  );
  return `Source: ${parts.join("; ")}`;
}

function Report({ answerId }: { answerId: number }) {
  const [state, setState] = useState<"idle" | "sending" | "reported">("idle");
  const send = () => {
    setState("sending");
    reportAnswer(answerId).then(
      () => setState("reported"),
      () => setState("idle"),
    );
  };
  return (
    <div className="msg-actions">
      <button
        type="button"
        className="icon-button"
        aria-label="Report wrong answer"
        disabled={state !== "idle"}
        onClick={send}
      >
        <Flag aria-hidden="true" />
      </button>
      {state === "reported" && <span className="msg-note">Reported. Thank you.</span>}
    </div>
  );
}

function AnswerView({ answer }: { answer: Answer }) {
  if (answer.status === "fallback") {
    return (
      <div className="msg msg-fallback">
        <AlertCircle aria-hidden="true" />
        <p>{answer.message}</p>
      </div>
    );
  }
  return (
    <div className="msg msg-answer">
      <p>
        {answer.text}
        {answer.status === "streaming" && <span className="caret" aria-hidden="true" />}
      </p>
      {answer.status === "done" && answer.sources.length > 0 && (
        <div className="msg-source">
          <FileText aria-hidden="true" />
          <span>{sourceLine(answer.sources)}</span>
        </div>
      )}
      {answer.status === "done" && answer.answerId !== null && (
        <Report answerId={answer.answerId} />
      )}
    </div>
  );
}

export function Turn({ turn }: { turn: TurnData }) {
  const { scheme, semester, branch } = turn.profile;
  return (
    <>
      <div className="msg msg-student">
        <p>{turn.question}</p>
        <p className="msg-note">{`Scheme ${scheme}, semester ${semester}, ${branch}`}</p>
      </div>
      <AnswerView answer={turn.answer} />
    </>
  );
}
