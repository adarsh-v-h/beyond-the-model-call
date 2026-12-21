import { ArrowUp } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ask, type AskEvent, type Options, type Profile } from "../api/client";
import { ChoicesError } from "../components/ChoicesError";
import { Nav } from "../components/Nav";
import { useOptions } from "../components/options";
import { Main, PageStart } from "../components/PageStart";
import { ProfileLine } from "../components/ProfileLine";
import {
  ProfileFields,
  type ProfileErrors,
  type ProfileKey,
  type SelectRefs,
} from "../components/ProfileFields";
import { FAILED, Turn, failedAnswer, type Answer, type TurnData } from "../components/Turn";
import { loadProfile, saveProfile } from "../storage";

const SAMPLES = [
  "When is the BCS501 exam?",
  "What is the late fee for exam registration?",
  "Can I take a calculator into the exam hall?",
];

const MISSING: Record<ProfileKey, string> = {
  scheme: "Pick a scheme",
  semester: "Pick a semester",
  branch: "Pick a branch",
};

const PROFILE_KEYS = Object.keys(MISSING) as ProfileKey[];

const PREVIOUS_REPLY_LENGTH = 4000;

function keepOffered(profile: Profile, options: Options): Profile {
  const offered: Record<ProfileKey, string[]> = {
    scheme: options.schemes,
    semester: options.semesters.map(String),
    branch: options.branches.map((branch) => branch.code),
  };
  const kept = (key: ProfileKey) => (offered[key].includes(profile[key]) ? profile[key] : "");
  return { scheme: kept("scheme"), semester: kept("semester"), branch: kept("branch") };
}

function replyText(answer: Answer | undefined): string | undefined {
  if (answer?.status === "done") return answer.text.slice(-PREVIOUS_REPLY_LENGTH);
  if (answer?.status === "fallback" && answer.sendable) return answer.message.slice(-PREVIOUS_REPLY_LENGTH);
  return undefined;
}

function applyEvent(answer: Answer, event: AskEvent): Answer {
  if (event.type === "token") {
    return answer.status === "streaming" ? { status: "streaming", text: answer.text + event.text } : answer;
  }
  if (event.type === "done") {
    return { status: "done", text: event.answer, sources: event.sources, answerId: event.answer_id };
  }
  if (event.kind === "closing") return { status: "reaction" };
  return {
    status: "fallback",
    message: event.message,
    error: event.kind === "error",
    sendable: event.path === "fallback",
  };
}

export function Chat() {
  const { options, loaded, failed } = useOptions();
  const [profile, setProfile] = useState<Profile>(loadProfile);
  const [errors, setErrors] = useState<ProfileErrors>({});
  const [turns, setTurns] = useState<TurnData[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [changing, setChanging] = useState(false);
  const selectRefs: SelectRefs = useRef({});
  const nextId = useRef(0);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!loaded) return;
    const kept = keepOffered(loadProfile(), options);
    saveProfile(kept);
    setProfile(kept);
  }, [loaded, options]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [turns]);

  useEffect(() => {
    if (changing) selectRefs.current.scheme?.focus();
  }, [changing]);

  const changeProfile = (key: ProfileKey, value: string) => {
    const next = { ...profile, [key]: value };
    setProfile(next);
    saveProfile(next);
    if (value) setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const update = (id: number, change: (answer: Answer) => Answer) =>
    setTurns((all) =>
      all.map((turn) => (turn.id === id ? { ...turn, answer: change(turn.answer) } : turn)),
    );

  const send = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    const missing = PROFILE_KEYS.filter((key) => !profile[key]);
    if (missing.length > 0) {
      setErrors(Object.fromEntries(missing.map((key) => [key, MISSING[key]])));
      selectRefs.current[missing[0]]?.focus();
      return;
    }
    const previousReply = replyText(turns.at(-1)?.answer);
    const id = nextId.current++;
    setQuestion("");
    setBusy(true);
    setChanging(false);
    setTurns((all) => [
      ...all,
      { id, question: trimmed, profile, answer: { status: "streaming", text: "" } },
    ]);
    const failed = (answer: Answer): Answer =>
      answer.status === "streaming" ? { status: "fallback", message: FAILED, error: true, sendable: false } : answer;
    try {
      await ask(
        trimmed,
        profile,
        (event) => update(id, (answer) => applyEvent(answer, event)),
        previousReply,
      );
      update(id, failed);
    } catch (error) {
      update(id, () => failedAnswer(error));
    } finally {
      setBusy(false);
    }
  };

  const incomplete = PROFILE_KEYS.some((key) => !profile[key]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send(question);
  };

  return (
    <div className="shell shell-chat">
      <PageStart title="Ask" />
      <Nav />
      <Main className="shell-main">
        <div className="page page-narrow">
          {turns.length === 0 && (
            <div className="chat-intro stack">
              <h1>What do you need to know?</h1>
              {incomplete && <p className="soft">Answers depend on scheme, semester and branch.</p>}
            </div>
          )}
          <div role="log" aria-live="polite" aria-label="Chat">
            {turns.map((turn, index) => (
              <Turn key={turn.id} turn={turn} previous={turns[index - 1]?.profile} />
            ))}
          </div>
          <div ref={end} />
        </div>
      </Main>
      <footer className="page page-narrow chat-footer stack">
        {turns.length === 0 || changing || incomplete ? (
          <ProfileFields
            options={options}
            profile={profile}
            errors={errors}
            selectRefs={selectRefs}
            onChange={changeProfile}
          />
        ) : (
          <ProfileLine profile={profile} onChange={() => setChanging(true)} />
        )}
        {failed && <ChoicesError />}
        <form className="chat-form" onSubmit={submit}>
          <div className="field">
            <label className="visually-hidden" htmlFor="question">
              Your question
            </label>
            <input
              id="question"
              name="question"
              className="input input-pill"
              placeholder="Ask about dates, fees or rules"
              autoComplete="off"
              enterKeyHint="send"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
            />
          </div>
          <button type="submit" className="pill pill-large pill-round" aria-label="Send" disabled={busy}>
            <ArrowUp aria-hidden="true" />
          </button>
        </form>
        {turns.length === 0 && (
          <div className="chips">
            {SAMPLES.map((sample) => (
              <button
                key={sample}
                type="button"
                className="chip"
                disabled={busy}
                onClick={() => void send(sample)}
              >
                {sample}
              </button>
            ))}
          </div>
        )}
      </footer>
    </div>
  );
}
