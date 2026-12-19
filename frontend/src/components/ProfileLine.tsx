import type { Profile } from "../api/client";
import { profileLine } from "./audience";

export function ProfileLine({ profile, onChange }: { profile: Profile; onChange: () => void }) {
  return (
    <div className="profile-line">
      <span>{profileLine(profile)}</span>
      <button type="button" className="quiet-button" onClick={onChange}>
        Change
      </button>
    </div>
  );
}
