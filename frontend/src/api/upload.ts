export class UploadFailure extends Error {
  constructor(readonly status: number) {
    super("Upload failed");
  }
}

export async function uploadDocument(form: {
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
  const response = await fetch("/api/admin/documents", { method: "POST", body });
  if (!response.ok) throw new UploadFailure(response.status);
  return response.json();
}
