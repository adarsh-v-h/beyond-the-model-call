import type { Choice } from "./fields";

type Audience = { scheme: string; semester: string; branch: string };

export const SEPARATOR = " · ";

export const ALL: Choice = { value: "all", text: "All" };

export const profileLine = ({ scheme, semester, branch }: Audience) =>
  [scheme, `Semester ${semester}`, branch].join(SEPARATOR);

export const audienceLine = ({ scheme, semester, branch }: Audience) =>
  `Scheme ${scheme}, semester ${semester}, ${branch}`;

export const audienceInShort = ({ scheme, semester, branch }: Audience) =>
  scheme === ALL.value && semester === ALL.value && branch === ALL.value
    ? "All students"
    : [
        scheme === ALL.value ? "All schemes" : scheme,
        semester === ALL.value ? "All semesters" : `Sem ${semester}`,
        branch === ALL.value ? "All branches" : branch,
      ].join(SEPARATOR);

export const valueInWords = (value: string) => (value === ALL.value ? ALL.text : value);
