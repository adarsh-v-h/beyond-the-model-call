import { ArrowUp } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { ask, getOptions, type AskEvent, type Options, type Profile } from "../api/client";
import { Nav } from "../components/Nav";
import {
  ProfileFields,
  type ProfileErrors,
  type ProfileKey,
  type SelectRefs,
} from "../components/ProfileFields";
import { FAILED, Turn, type Answer, type TurnData } from "../components/Turn";
import { loadProfile, saveProfile } from "../profile";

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

const EMPTY_OPTIONS: Options = { schemes: [], semesters: [], branches: [], categories: [] };

function applyEvent(answer: Answer, event: AskEvent): Answer {
  if (event.type === "token") {
    return answer.status === "streaming" ? { status: "streaming", text: answer.text + event.text } : answer;
  }
  if (event.type === "done") {
    return { status: "done", text: event.answer, sources: event.sources, answerId: event.answer_id };
  }
  return { status: "fallback", message: event.message };
}

export function Chat() {
  const [options, setOptions] = useState<Options>(EMPTY_OPTIONS);
  const [profile, setProfile] = useState<Profile>(loadProfile);
  const [errors, setErrors] = useState<ProfileErrors>({});
  const [turns, setTurns] = useState<TurnData[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const selectRefs: SelectRefs = useRef({});
  const nextId = useRef(0);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getOptions().then(setOptions, () => undefined);
  }, []);

  useEffect(() => {
    if (typeof end.current?.scrollIntoView === "function") {
      end.current.scrollIntoView({ block: "end" });
    }
  }, [turns]);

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
    const missing = (Object.keys(MISSING) as ProfileKey[]).filter((key) => !profile[key]);
    if (missing.length > 0) {
      setErrors(Object.fromEntries(missing.map((key) => [key, MISSING[key]])));
      selectRefs.current[missing[0]]?.focus();
      return;
    }
    const id = nextId.current++;
    setQuestion("");
    setBusy(true);
    setTurns((all) => [
      ...all,
      { id, question: trimmed, profile, answer: { status: "streaming", text: "" } },
    ]);
    const failed = (answer: Answer): Answer =>
      answer.status === "streaming" ? { status: "fallback", message: FAILED } : answer;
    try {
      await ask(trimmed, profile, (event) => update(id, (answer) => applyEvent(answer, event)));
      update(id, failed);
    } catch {
      update(id, () => ({ status: "fallback", message: FAILED }));
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send(question);
  };

  return (
    <div className="shell shell-chat">
      <Nav>
        <Link className="nav-link" to="/">
          Home
        </Link>
      </Nav>
      <div className="page page-narrow chat-profile">
        <ProfileFields
          options={options}
          profile={profile}
          errors={errors}
          selectRefs={selectRefs}
          onChange={changeProfile}
        />
      </div>
      <main className="shell-main">
        <div className="page page-narrow">
          {turns.length === 0 && (
            <div className="chat-intro stack">
              <h1>What do you need to know?</h1>
              <p className="soft">
                Pick your scheme, semester and branch, then ask. Answers come only from approved
                exam documents.
              </p>
            </div>
          )}
          <div role="log" aria-live="polite" aria-label="Chat">
            {turns.map((turn) => (
              <Turn key={turn.id} turn={turn} />
            ))}
          </div>
          <div ref={end} />
        </div>
      </main>
      <footer className="page page-narrow chat-footer stack">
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
        <form className="chat-form" onSubmit={submit}>
          <div className="field">
            <label className="label" htmlFor="question">
              Your question
            </label>
            <input
              id="question"
              name="question"
              className="input input-pill"
              maxLength={500}
              autoComplete="off"
              enterKeyHint="send"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
            />
          </div>
          <button type="submit" className="pill pill-large" disabled={busy}>
            Send
            <ArrowUp aria-hidden="true" />
          </button>
        </form>
      </footer>
    </div>
  );
}
