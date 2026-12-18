const SITE = "exam help";

export const MAIN_ID = "main";

export function PageStart({ title }: { title?: string }) {
  return (
    <>
      <title>{title ? `${title} · ${SITE}` : SITE}</title>
      <a className="pill pill-small skip-link" href={`#${MAIN_ID}`}>
        Skip to content
      </a>
    </>
  );
}
