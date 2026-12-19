import type { ReactNode } from "react";
import { SEPARATOR } from "./audience";

const SITE = "exam help";

const MAIN_ID = "main";

export function PageStart({ title }: { title?: string }) {
  return (
    <>
      <title>{title ? `${title}${SEPARATOR}${SITE}` : SITE}</title>
      <a className="pill pill-small skip-link" href={`#${MAIN_ID}`}>
        Skip to content
      </a>
    </>
  );
}

export function Main({ className, children }: { className: string; children: ReactNode }) {
  return (
    <main id={MAIN_ID} tabIndex={-1} className={className}>
      {children}
    </main>
  );
}
