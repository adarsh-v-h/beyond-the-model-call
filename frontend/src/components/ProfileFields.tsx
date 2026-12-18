import { AlertCircle } from "lucide-react";
import type { RefObject } from "react";
import type { Options, Profile } from "../api/client";

export type ProfileKey = keyof Profile;
export type ProfileErrors = Partial<Record<ProfileKey, string>>;
export type SelectRefs = RefObject<Partial<Record<ProfileKey, HTMLSelectElement | null>>>;

type Props = {
  options: Options;
  profile: Profile;
  errors: ProfileErrors;
  selectRefs: SelectRefs;
  onChange: (key: ProfileKey, value: string) => void;
};

type Choice = { value: string; text: string };

function Field({
  name,
  label,
  choices,
  profile,
  errors,
  selectRefs,
  onChange,
}: Pick<Props, "profile" | "errors" | "selectRefs" | "onChange"> & {
  name: ProfileKey;
  label: string;
  choices: Choice[];
}) {
  const error = errors[name];
  const errorId = `${name}-error`;
  return (
    <div className="field">
      <label className="label" htmlFor={name}>
        {label}
      </label>
      <select
        ref={(element) => {
          selectRefs.current[name] = element;
        }}
        id={name}
        name={name}
        className="select"
        value={profile[name]}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        onChange={(event) => onChange(name, event.target.value)}
      >
        <option value="">Select</option>
        {choices.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.text}
          </option>
        ))}
      </select>
      {error && (
        <p className="error" id={errorId}>
          <AlertCircle aria-hidden="true" />
          {error}
        </p>
      )}
    </div>
  );
}

export function ProfileFields({ options, ...shared }: Props) {
  return (
    <div className="field-row">
      <Field
        {...shared}
        name="scheme"
        label="Scheme"
        choices={options.schemes.map((scheme) => ({ value: scheme, text: scheme }))}
      />
      <Field
        {...shared}
        name="semester"
        label="Semester"
        choices={options.semesters.map((n) => ({ value: String(n), text: `Semester ${n}` }))}
      />
      <Field
        {...shared}
        name="branch"
        label="Branch"
        choices={options.branches.map((branch) => ({ value: branch.code, text: branch.name }))}
      />
    </div>
  );
}
