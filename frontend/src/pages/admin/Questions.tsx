import { useCallback, useEffect, useState } from "react";
import {
  listReported,
  listUnanswered,
  type SavedAnswer,
  type Unanswered,
} from "../../api/admin";
import { AnswerCard } from "../../components/admin/AnswerCard";
import { AdminPage, Waiting, audienceLine } from "../../components/admin/shared";

export function Questions() {
  const [reported, setReported] = useState<SavedAnswer[] | null>(null);
  const [unanswered, setUnanswered] = useState<Unanswered[] | null>(null);
  const [loadError, setLoadError] = useState("");

  const reloadReported = useCallback(
    () => listReported().then(setReported, (error: Error) => setLoadError(error.message)),
    [],
  );

  useEffect(() => {
    void reloadReported();
    listUnanswered().then(setUnanswered, (error: Error) => setLoadError(error.message));
  }, [reloadReported]);

  return (
    <AdminPage title="Questions">
      <h1>Questions</h1>
      {loadError && (
        <p className="error" role="alert">
          {loadError}
        </p>
      )}
      <section className="stack">
        <h2>Reported answers</h2>
        {!reported && !loadError && <Waiting />}
        {reported?.length === 0 && <p className="soft">No reported answers.</p>}
        {reported?.map((answer) => (
          <AnswerCard key={answer.id} answer={answer} onChanged={() => void reloadReported()} />
        ))}
      </section>
      <section className="stack">
        <h2>Unanswered questions</h2>
        {reported && !unanswered && !loadError && <Waiting />}
        {unanswered?.length === 0 && <p className="soft">Nothing unanswered.</p>}
        {unanswered && unanswered.length > 0 && (
          <div className="table-wrap" role="region" tabIndex={0} aria-label="Unanswered questions">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Question</th>
                  <th scope="col">Audience</th>
                  <th scope="col" className="num">
                    Asked
                  </th>
                </tr>
              </thead>
              <tbody>
                {unanswered.map((item) => (
                  <tr key={item.id}>
                    <td className="wrap">{item.question_text}</td>
                    <td>{audienceLine(item)}</td>
                    <td className="num">{item.asked_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </AdminPage>
  );
}
