import { AlertCircle } from "lucide-react";
import type { ReactNode, Ref } from "react";

export type Choice = { value: string; text: string };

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
  onChange,
  name,
  placeholder,
  error,
  ref,
}: {
  id: string;
  label: string;
  value: string;
  choices: Choice[];
  onChange: (value: string) => void;
  name?: string;
  placeholder?: string;
  error?: string;
  ref?: Ref<HTMLSelectElement>;
}) {
  const messageId = `${id}-message`;
  return (
    <div className="field">
      <label className="label" htmlFor={id}>
        {label}
      </label>
      <select
        ref={ref}
        id={id}
        name={name}
        className="select"
        value={value}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? messageId : undefined}
        onChange={(event) => onChange(event.target.value)}
      >
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {choices.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.text}
          </option>
        ))}
      </select>
      {error && <FieldError id={messageId}>{error}</FieldError>}
    </div>
  );
}
