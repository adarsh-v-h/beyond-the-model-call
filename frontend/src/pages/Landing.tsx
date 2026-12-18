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
        <section className="hero stack">
          <h1>Exam answers, straight from the circular.</h1>
          <p className="soft">
            Ask about timetables, fees, results and revaluation. Every answer names its document.
          </p>
          <Link className="pill" to="/demo">
            Take a demo
          </Link>
        </section>
        <section className="tiles" aria-label="What it does">
          <article className="card tile tile-wide tile-example">
            <div className="stack">
              <span className="soft">Sample</span>
              <div className="msg msg-student">
                <p>When is the BCS501 exam?</p>
              </div>
              <div className="msg msg-answer">
                <p>Tuesday, 12 January 2027, from 2.00 pm to 5.00 pm.</p>
                <div className="msg-source">
                  <FileText aria-hidden="true" />
                  <span className="msg-source-text">
                    Source: B.E. time table, 2022 scheme, 5th semester
                  </span>
                </div>
              </div>
            </div>
            <p className="dots dots-number" aria-hidden="true">
              12<i className="dots-accent">.</i>01
            </p>
          </article>
          <article className="card tile">
            <h2>Your branch comes first.</h2>
            <div className="tile-pair">
              <div className="stat">
                <p className="dots dots-label">CS</p>
                <p className="soft">its own notice</p>
              </div>
              <div className="stat">
                <p className="dots dots-label">EC</p>
                <p className="soft">the common circular</p>
              </div>
            </div>
          </article>
          <article className="card tile">
            <h2>It says so when it does not know.</h2>
            <p className="soft">
              No guessed dates or fees. If the documents do not have it, it sends you to the exam
              section.
            </p>
          </article>
        </section>
      </main>
      <footer className="page site-footer soft">
        <p>College project. Not an official exam service.</p>
      </footer>
    </div>
  );
}
