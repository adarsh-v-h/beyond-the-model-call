import { Link } from "react-router";

export function NotFound() {
  return (
    <main className="page not-found stack">
      <h1>Page not found</h1>
      <Link className="pill" to="/">
        Go home
      </Link>
    </main>
  );
}
