import { Link } from "react-router";
import { Nav } from "../components/Nav";
import { Main, PageStart } from "../components/PageStart";

export function NotFound() {
  return (
    <div className="shell">
      <PageStart title="Page not found" />
      <Nav />
      <Main className="shell-main page not-found">
        <div className="stack">
          <h1>Page not found</h1>
          <Link className="pill" to="/">
            Go home
          </Link>
        </div>
      </Main>
    </div>
  );
}
