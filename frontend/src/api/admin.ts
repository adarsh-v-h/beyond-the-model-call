export type DocumentRow = {
  id: number;
  title: string;
  issued_on: string;
  uploaded_at: string;
  status: string;
  pieces: number;
};
export type Match = {
  id: number;
  document_title: string;
  text: string;
  scheme: string;
  semester: string;
  branch: string;
  similarity: number;
};
export type Piece = {
  id: number;
  page_no: number | null;
  text: string;
  scheme: string | null;
  semester: string | null;
  branch: string | null;
  category: string | null;
  status: string;
  matches: Match[];
};
export type DocumentDetail = {
  id: number;
  title: string;
  issued_on: string;
  status: string;
  pages: number;
  pieces: Piece[];
};
export type PieceChanges = Partial<Pick<Piece, "text" | "scheme" | "semester" | "branch" | "category">>;
export type Action = {
  chunk_id: number;
  action: "add" | "replace" | "update" | "skip";
  target_id?: number;
};
export type ApproveResult = { invalidated: number[]; blocked: number[] };
export type Unanswered = {
  id: number;
  question_text: string;
  scheme: string;
  semester: string;
  branch: string;
  asked_count: number;
};
export type SavedAnswer = {
  id: number;
  question_text: string | null;
  answer_text: string;
  scheme: string;
  semester: string;
  branch: string;
  reports: number;
  is_valid: boolean;
  is_manual: boolean;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly fromServer: boolean,
  ) {
    super(message);
  }
}

async function failure(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null);
  const detail = body?.detail;
  const sent = Array.isArray(detail) ? detail[0]?.msg : detail;
  const fromServer = typeof sent === "string" && sent !== "";
  return new ApiError(fromServer ? sent : "Request failed", response.status, fromServer);
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) throw await failure(response);
  return response.json();
}

const send = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const listDocuments = () => call<DocumentRow[]>("/api/admin/documents");

export function uploadDocument(form: {
  file: File;
  title: string;
  issued_on: string;
  scheme: string;
  semester: string;
}): Promise<{ id: number; pieces: number }> {
  const body = new FormData();
  body.append("file", form.file);
  body.append("title", form.title);
  body.append("issued_on", form.issued_on);
  body.append("scheme", form.scheme);
  body.append("semester", form.semester);
  return call("/api/admin/documents", { method: "POST", body });
}

export const getDocument = (id: number) => call<DocumentDetail>(`/api/admin/documents/${id}`);

export const pageUrl = (id: number, page: number) => `/api/admin/documents/${id}/pages/${page}`;

export const editPiece = (id: number, changes: PieceChanges) =>
  call<Piece>(`/api/admin/chunks/${id}`, send("PATCH", changes));

export const approveDocument = (id: number, actions: Action[]) =>
  call<ApproveResult>(`/api/admin/documents/${id}/approve`, send("POST", { actions }));

export const withdrawDocument = (id: number) =>
  call<ApproveResult>(`/api/admin/documents/${id}/withdraw`, { method: "POST" });

export const listUnanswered = () => call<Unanswered[]>("/api/admin/unanswered");

export const listReported = () => call<SavedAnswer[]>("/api/admin/answers?reported=true");

export const editAnswer = (id: number, changes: { answer_text?: string; is_valid?: boolean }) =>
  call<SavedAnswer>(`/api/admin/answers/${id}`, send("PATCH", changes));
