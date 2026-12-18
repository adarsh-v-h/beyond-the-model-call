import type { Profile } from "../api/client";

export function ProfileLine({ profile, onChange }: { profile: Profile; onChange: () => void }) {
  return (
    <div className="profile-line">
      <span>{`${profile.scheme} · Semester ${profile.semester} · ${profile.branch}`}</span>
      <button type="button" className="quiet-button" onClick={onChange}>
        Change
      </button>
    </div>
  );
}
