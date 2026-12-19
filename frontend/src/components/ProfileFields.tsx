import type { RefObject } from "react";
import type { Options, Profile } from "../api/client";
import { SelectField, type Choice } from "./fields";
import { schemeChoice, semesterChoice } from "./options";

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
  return (
    <SelectField
      ref={(element) => {
        selectRefs.current[name] = element;
      }}
      id={name}
      name={name}
      label={label}
      value={profile[name]}
      choices={choices}
      placeholder="Select"
      error={errors[name]}
      onChange={(value) => onChange(name, value)}
    />
  );
}

export function ProfileFields({ options, ...shared }: Props) {
  return (
    <div className="field-row">
      <Field
        {...shared}
        name="scheme"
        label="Scheme"
        choices={options.schemes.map(schemeChoice)}
      />
      <Field
        {...shared}
        name="semester"
        label="Semester"
        choices={options.semesters.map(semesterChoice)}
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
