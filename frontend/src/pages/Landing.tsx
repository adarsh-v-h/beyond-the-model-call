import { FileText } from "lucide-react";
import { Link } from "react-router";
import { Nav } from "../components/Nav";
import { MAIN_ID, PageStart } from "../components/PageStart";

export function Landing() {
  return (
    <div className="shell">
      <PageStart />
      <Nav />
      <main id={MAIN_ID} tabIndex={-1} className="shell-main page">
        <section className="hero">
          <div className="hero-text stack">
            <h1>Exam answers, straight from the circular.</h1>
            <p className="soft">
              Ask about timetables, fees, results and revaluation. Every answer names its document.
            </p>
            <Link className="pill" to="/demo">
              Take a demo
            </Link>
          </div>
          <article className="card tile-example stack">
            <span className="soft">Sample</span>
            <div className="msg msg-student">
              <p>When is the BCS501 exam?</p>
            </div>
            <div className="msg msg-answer">
              <p>Tuesday, 12 January 2027, from 2.00 pm to 5.00 pm.</p>
              <div className="msg-source">
                <FileText aria-hidden="true" />
                <span className="msg-source-text">
                  Source: B.E. timetable, 2022 scheme, 5th semester, page 2
                </span>
              </div>
            </div>
          </article>
        </section>
        <section className="tiles" aria-label="What it does">
          <article className="card stack">
            <h2>Your branch comes first.</h2>
            <p className="soft">
              If your branch has its own notice, the answer uses that, not the common circular.
            </p>
          </article>
          <article className="card stack">
            <h2>It says so when it does not know.</h2>
            <p className="soft">No guessed dates or fees. It sends you to the exam section.</p>
          </article>
        </section>
      </main>
      <footer className="page site-footer soft">
        <p>College project. Not an official exam service.</p>
        <Link to="/admin">Admin</Link>
      </footer>
    </div>
  );
}
