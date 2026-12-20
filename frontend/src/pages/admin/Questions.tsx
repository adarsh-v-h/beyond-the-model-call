import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";
import {
  listReported,
  listUnanswered,
  removeUnanswered,
  type SavedAnswer,
  type Unanswered,
} from "../../api/admin";
import { AnswerCard } from "../../components/admin/AnswerCard";
import { AdminPage } from "../../components/admin/shared";
import { Waiting } from "../../components/Waiting";
import { valueInWords } from "../../components/audience";

const UNANSWERED_HEADING = "unanswered-heading";

function Section({
  title,
  headingId,
  count,
  children,
}: {
  title: string;
  headingId?: string;
  count: number;
  children: ReactNode;
}) {
  return (
    <section className="admin-section stack">
      <h2 id={headingId} className="admin-section-head">
        {title} <span className="soft">{count}</span>
      </h2>
      {children}
      {count === 0 && <p className="soft">None.</p>}
    </section>
  );
}

export function Questions() {
  const [reported, setReported] = useState<SavedAnswer[] | null>(null);
  const [unanswered, setUnanswered] = useState<Unanswered[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [saved, setSaved] = useState(false);
  const [removing, setRemoving] = useState<number[]>([]);
  const [removeFailed, setRemoveFailed] = useState(false);

  const reloadReported = useCallback(
    () => listReported().then(setReported, () => setLoadFailed(true)),
    [],
  );

  useEffect(() => {
    void reloadReported();
    listUnanswered().then(setUnanswered, () => setLoadFailed(true));
  }, [reloadReported]);

  const markDone = async (id: number) => {
    setRemoveFailed(false);
    setRemoving((ids) => [...ids, id]);
    try {
      await removeUnanswered(id);
      setUnanswered((rows) => rows && rows.filter((row) => row.id !== id));
    } catch {
      setRemoveFailed(true);
    }
    setRemoving((ids) => ids.filter((other) => other !== id));
  };

  return (
    <AdminPage title="Questions">
      <h1>Questions</h1>
      {loadFailed && (
        <p className="error" role="alert">
          Could not load. Reload the page.
        </p>
      )}
      {!loadFailed && !(reported && unanswered) && <Waiting />}
      {reported && (
        <Section title="Reported answers" count={reported.length}>
          {saved && (
            <p className="saved-line" role="status">
              Saved. Students see this answer now.
            </p>
          )}
          {reported.map((answer) => (
            <AnswerCard
              key={answer.id}
              answer={answer}
              onChanged={(edited) => {
                setSaved(edited);
                void reloadReported();
              }}
            />
          ))}
        </Section>
      )}
      {unanswered && (
        <Section title="Unanswered" headingId={UNANSWERED_HEADING} count={unanswered.length}>
          {removeFailed && (
            <p className="error" role="alert">
              Could not remove it. Try again.
            </p>
          )}
          {unanswered.length > 0 && (
            <p className="soft">Exam questions that no document answers. The most asked come first.</p>
          )}
          {unanswered.length > 0 && (
            <div className="table-wrap" role="region" tabIndex={0} aria-labelledby={UNANSWERED_HEADING}>
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">
                      <span className="visually-hidden">Question</span>
                    </th>
                    <th scope="col">Topic</th>
                    <th scope="col">Scheme</th>
                    <th scope="col">Sem</th>
                    <th scope="col">Branch</th>
                    <th scope="col" className="num">
                      Times asked
                    </th>
                    <th scope="col">
                      <span className="visually-hidden">Action</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {unanswered.map((item) => (
                    <tr key={item.id}>
                      <td className="wrap">
                        {item.question_text}
                        {item.answered_by && (
                          <p className="soft">
                            Answered by{" "}
                            <Link to={`/admin/documents/${item.answered_by.id}`}>
                              {item.answered_by.title}
                            </Link>
                          </p>
                        )}
                      </td>
                      <td>{item.category}</td>
                      <td>{valueInWords(item.scheme)}</td>
                      <td>{valueInWords(item.semester)}</td>
                      <td>{valueInWords(item.branch)}</td>
                      <td className="num">{item.asked_count}</td>
                      <td>
                        <button
                          type="button"
                          className="quiet-button"
                          aria-label={`Done: ${item.question_text}`}
                          disabled={removing.includes(item.id)}
                          onClick={() => void markDone(item.id)}
                        >
                          Done
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>
      )}
    </AdminPage>
  );
}
