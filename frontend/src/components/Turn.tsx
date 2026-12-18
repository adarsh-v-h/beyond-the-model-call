import { AlertCircle, FileText, Flag } from "lucide-react";
import { useState } from "react";
import { reportAnswer, type Profile, type Source } from "../api/client";

export type Answer =
  | { status: "streaming"; text: string }
  | { status: "done"; text: string; sources: Source[]; answerId: number | null }
  | { status: "fallback"; message: string };

export type TurnData = { id: number; question: string; profile: Profile; answer: Answer };

export const FAILED = "Something went wrong. Please try again.";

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
    <>
      {state === "reported" && <span>Reported. Thank you.</span>}
      <button
        type="button"
        className="icon-button"
        aria-label="Report wrong answer"
        disabled={state !== "idle"}
        onClick={send}
      >
        <Flag aria-hidden="true" />
      </button>
    </>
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
        {answer.status === "streaming" &&
          (answer.text ? (
            <span className="caret" aria-hidden="true" />
          ) : (
            <span className="waiting" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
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
