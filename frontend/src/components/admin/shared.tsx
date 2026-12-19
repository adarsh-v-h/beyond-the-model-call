import type { ReactNode } from "react";
import { NavLink } from "react-router";
import type { Options } from "../../api/client";
import type { Choice } from "../fields";
import { schemeChoice, semesterChoice } from "../options";
import { Nav } from "../Nav";

type Audience = { scheme: string; semester: string; branch: string };

const ALL: Choice = { value: "all", text: "All" };

export const schemeChoices = (options: Options): Choice[] => [
  ALL,
  ...options.schemes.map(schemeChoice),
];
export const semesterChoices = (options: Options): Choice[] => [
  ALL,
  ...options.semesters.map(semesterChoice),
];
export const branchChoices = (options: Options): Choice[] => [
  ALL,
  ...options.branches.map((branch) => ({ value: branch.code, text: branch.code })),
];
export const categoryChoices = (options: Options): Choice[] =>
  options.categories.map((name) => ({ value: name, text: name }));

export const audienceLine = ({ scheme, semester, branch }: Audience) =>
  `Scheme ${scheme}, semester ${semester}, ${branch}`;

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`badge badge-${status}`}>{status.charAt(0).toUpperCase() + status.slice(1)}</span>
  );
}

export function AdminPage({ children }: { children: ReactNode }) {
  return (
    <div className="shell">
      <Nav>
        <nav className="nav-links" aria-label="Admin">
          <NavLink className="nav-link" to="/admin" end>
            Documents
          </NavLink>
          <NavLink className="nav-link" to="/admin/questions">
            Questions
          </NavLink>
        </nav>
      </Nav>
      <main className="shell-main page admin-page stack">{children}</main>
    </div>
  );
}
