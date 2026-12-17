import type { Profile } from "./api/client";

const KEYS = ["scheme", "semester", "branch"] as const;

export function loadProfile(): Profile {
  const [scheme, semester, branch] = KEYS.map((key) => localStorage.getItem(`exam.${key}`) ?? "");
  return { scheme, semester, branch };
}

export function saveProfile(profile: Profile): void {
  for (const key of KEYS) localStorage.setItem(`exam.${key}`, profile[key]);
}
