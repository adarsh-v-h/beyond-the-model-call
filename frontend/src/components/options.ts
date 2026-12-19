import { useEffect, useState } from "react";
import { getOptions, type Options } from "../api/client";
import type { Choice } from "./fields";

const NO_OPTIONS: Options = { schemes: [], semesters: [], branches: [], categories: [] };

type Loading = { options: Options; loaded: boolean; failed: boolean };

export function useOptions(): Loading {
  const [state, setState] = useState<Loading>({ options: NO_OPTIONS, loaded: false, failed: false });
  useEffect(() => {
    getOptions().then(
      (options) => setState({ options, loaded: true, failed: false }),
      () => setState({ options: NO_OPTIONS, loaded: false, failed: true }),
    );
  }, []);
  return state;
}

export const schemeChoice = (scheme: string): Choice => ({ value: scheme, text: scheme });

export const semesterChoice = (semester: number): Choice => ({
  value: String(semester),
  text: `Semester ${semester}`,
});
