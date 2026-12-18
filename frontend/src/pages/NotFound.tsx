import { Link } from "react-router";
import { MAIN_ID, PageStart } from "../components/PageStart";

export function NotFound() {
  return (
    <>
      <PageStart title="Page not found" />
      <main id={MAIN_ID} tabIndex={-1} className="page not-found stack">
        <h1>Page not found</h1>
        <Link className="pill" to="/">
          Go home
        </Link>
      </main>
    </>
  );
}
