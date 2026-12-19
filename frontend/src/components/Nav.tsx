import type { ReactNode } from "react";
import { Link } from "react-router";

export function Nav({ children }: { children?: ReactNode }) {
  return (
    <header className="nav">
      <div className="page nav-inner">
        <Link className="brand dots" to="/">
          exam help<span className="dots-accent" aria-hidden="true">
            .
          </span>
        </Link>
        {children}
      </div>
    </header>
  );
}
