import { jsonInit, request } from "./client";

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
  category: string | null;
  asked_count: number;
  answered_by?: { id: number; title: string };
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

export const listDocuments = () => request<DocumentRow[]>("/api/admin/documents");

export function uploadDocument(form: {
  file: File;
  title: string;
  issued_on: string;
  scheme: string;
  semester: string;
  is_sample?: boolean;
}): Promise<{ id: number; pieces: number }> {
  const body = new FormData();
  body.append("file", form.file);
  body.append("title", form.title);
  body.append("issued_on", form.issued_on);
  body.append("scheme", form.scheme);
  body.append("semester", form.semester);
  body.append("is_sample", String(form.is_sample ?? false));
  return request("/api/admin/documents", { method: "POST", body });
}

export const getDocument = (id: number) => request<DocumentDetail>(`/api/admin/documents/${id}`);

export const pageUrl = (id: number, page: number) => `/api/admin/documents/${id}/pages/${page}`;

export const editPiece = (id: number, changes: PieceChanges) =>
  request<Piece>(`/api/admin/chunks/${id}`, jsonInit("PATCH", changes));

export const approveDocument = (id: number, actions: Action[]) =>
  request<ApproveResult>(`/api/admin/documents/${id}/approve`, jsonInit("POST", { actions }));

export const withdrawDocument = (id: number) =>
  request<ApproveResult>(`/api/admin/documents/${id}/withdraw`, { method: "POST" });

export const restoreDocument = (id: number) =>
  request<{ pieces: number }>(`/api/admin/documents/${id}/restore`, { method: "POST" });

export const listUnanswered = () => request<Unanswered[]>("/api/admin/unanswered");

export const listReported = () => request<SavedAnswer[]>("/api/admin/answers?reported=true");

export const removeUnanswered = (id: number) =>
  request<void>(`/api/admin/unanswered/${id}`, { method: "DELETE" });

export const editAnswer = (id: number, changes: { answer_text?: string; is_valid?: boolean }) =>
  request<SavedAnswer>(`/api/admin/answers/${id}`, jsonInit("PATCH", changes));
