import type { Profile } from "./api/client";

export const STORAGE_PREFIX = "exam.";

const KEYS = ["scheme", "semester", "branch"] as const;
const SESSION_KEY = `${STORAGE_PREFIX}session`;

export function loadProfile(): Profile {
  const [scheme, semester, branch] = KEYS.map(
    (key) => localStorage.getItem(`${STORAGE_PREFIX}${key}`) ?? "",
  );
  return { scheme, semester, branch };
}

export function saveProfile(profile: Profile): void {
  for (const key of KEYS) localStorage.setItem(`${STORAGE_PREFIX}${key}`, profile[key]);
}

export function getSessionId(): string {
  let id = localStorage.getItem(SESSION_KEY);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(SESSION_KEY, id);
  }
  return id;
}
