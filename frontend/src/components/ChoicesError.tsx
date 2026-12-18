import { AlertCircle } from "lucide-react";

export function ChoicesError() {
  return (
    <p className="error" role="alert">
      <AlertCircle aria-hidden="true" />
      Could not load the choices. Reload the page.
    </p>
  );
}
