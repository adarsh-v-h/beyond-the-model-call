import { Link } from "react-router";
import { Nav } from "../components/Nav";

export function Landing() {
  return (
    <div className="shell">
      <Nav>
        <Link className="pill" to="/demo">
          Take a demo
        </Link>
      </Nav>
      <main className="shell-main page">
        <section className="hero stack">
          <h1>Exam answers, straight from the circular.</h1>
          <p className="soft">
            Ask about timetables, fees, results and revaluation. Every answer comes from an
            approved document, and shows which one.
          </p>
          <Link className="pill" to="/demo">
            Take a demo
          </Link>
        </section>
        <section className="tiles" aria-label="What it does">
          <article className="card tile tile-wide tile-example">
            <div className="stack">
              <span className="soft">Sample</span>
              <p className="tile-ask">When is the BCS501 exam?</p>
              <p>Tuesday, 12 January 2027, from 2.00 pm to 5.00 pm.</p>
              <p className="soft">Source: B.E. time table, 2022 scheme, 5th semester</p>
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
                <p className="soft">gets the CS notice</p>
              </div>
              <div className="stat">
                <p className="dots dots-label">EC</p>
                <p className="soft">gets the common circular</p>
              </div>
            </div>
          </article>
          <article className="card tile">
            <h2>It says so when it does not know.</h2>
            <p className="soft">
              No guessed dates and no guessed fees. If the documents do not have it, you are sent
              to the exam section.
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
