import { AlertCircle } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router";
import { getOptions, type Options } from "../../api/client";
import { Nav } from "../Nav";
import { MAIN_ID, PageStart } from "../PageStart";

export type Choice = { value: string; text: string };
export type Audience = { scheme: string; semester: string; branch: string };

const NO_OPTIONS: Options = { schemes: [], semesters: [], branches: [], categories: [] };

export function useOptions(): Options {
  const [options, setOptions] = useState(NO_OPTIONS);
  useEffect(() => {
    getOptions().then(setOptions, () => undefined);
  }, []);
  return options;
}

const ALL: Choice = { value: "all", text: "All" };

export const schemeChoices = (options: Options): Choice[] => [
  ALL,
  ...options.schemes.map((scheme) => ({ value: scheme, text: scheme })),
];
export const semesterChoices = (options: Options): Choice[] => [
  ALL,
  ...options.semesters.map((n) => ({ value: String(n), text: `Semester ${n}` })),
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

export function FieldError({ id, children }: { id: string; children: ReactNode }) {
  return (
    <p className="error" id={id}>
      <AlertCircle aria-hidden="true" />
      {children}
    </p>
  );
}

export function SelectField({
  id,
  label,
  value,
  choices,
  check = false,
  error,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  choices: Choice[];
  check?: boolean;
  error?: string;
  onChange: (value: string) => void;
}) {
  const messageId = `${id}-message`;
  const message = error ?? (check ? `Check the ${label.toLowerCase()}` : undefined);
  return (
    <div className="field">
      <label className="label" htmlFor={id}>
        {label}
      </label>
      <select
        id={id}
        className="select"
        value={value}
        aria-invalid={message ? true : undefined}
        aria-describedby={message ? messageId : undefined}
        onChange={(event) => onChange(event.target.value)}
      >
        {check && <option value="">Check</option>}
        {choices.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.text}
          </option>
        ))}
      </select>
      {message && <FieldError id={messageId}>{message}</FieldError>}
    </div>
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
