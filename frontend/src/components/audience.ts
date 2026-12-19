import type { Choice } from "./fields";

type Audience = { scheme: string; semester: string; branch: string };

export const SEPARATOR = " · ";

export const ALL: Choice = { value: "all", text: "All" };

export const profileLine = ({ scheme, semester, branch }: Audience) =>
  [scheme, `Semester ${semester}`, branch].join(SEPARATOR);

const isAll = (value: string) => value === ALL.value;

export const audienceLine = ({ scheme, semester, branch }: Audience) =>
  isAll(scheme) && isAll(semester) && isAll(branch)
    ? "All students"
    : [
        isAll(scheme) ? "All schemes" : `Scheme ${scheme}`,
        isAll(semester) ? "all semesters" : `semester ${semester}`,
        isAll(branch) ? "all branches" : branch,
      ].join(", ");

export const audienceInShort = ({ scheme, semester, branch }: Audience) =>
  isAll(scheme) && isAll(semester) && isAll(branch)
    ? "All students"
    : [
        isAll(scheme) ? "All schemes" : scheme,
        isAll(semester) ? "All semesters" : `Sem ${semester}`,
        isAll(branch) ? "All branches" : branch,
      ].join(SEPARATOR);

export const valueInWords = (value: string) => (isAll(value) ? ALL.text : value);
