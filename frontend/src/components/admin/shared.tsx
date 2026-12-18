import type { ReactNode } from "react";
import { NavLink } from "react-router";
import type { Options } from "../../api/client";
import type { Choice } from "../fields";
import { schemeChoice, semesterChoice } from "../options";
import { Nav } from "../Nav";
import { MAIN_ID, PageStart } from "../PageStart";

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

export const audienceInShort = ({ scheme, semester, branch }: Audience) =>
  scheme === "all" && semester === "all" && branch === "all"
    ? "All students"
    : [
        scheme === "all" ? "All schemes" : scheme,
        semester === "all" ? "All semesters" : `Sem ${semester}`,
        branch === "all" ? "All branches" : branch,
      ].join(" \u00b7 ");

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const dateInWords = (isoDate: string) => {
  const [year, month, day] = isoDate.split("-").map(Number);
  return `${day} ${MONTHS[month - 1]} ${year}`;
};

export function Waiting() {
  return (
    <span className="waiting" aria-hidden="true">
      <span />
      <span />
      <span />
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`badge badge-${status}`}>{status.charAt(0).toUpperCase() + status.slice(1)}</span>
  );
}

export function AdminPage({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <div className="shell">
      <PageStart title={title} />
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
      <main id={MAIN_ID} tabIndex={-1} className="shell-main page admin-page stack">{children}</main>
    </div>
  );
}
