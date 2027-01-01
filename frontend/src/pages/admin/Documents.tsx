import { AlertCircle, UploadCloud } from "lucide-react";
import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { listDocuments, uploadDocument, type DocumentRow } from "../../api/admin";
import { ApiError } from "../../api/client";
import {
  AdminPage,
  StatusBadge,
  dateInWords,
  schemeChoices,
  semesterChoices,
} from "../../components/admin/shared";
import { plural } from "../../components/admin/blocks";
import { Waiting } from "../../components/Waiting";
import { ChoicesError } from "../../components/ChoicesError";
import { FieldError, SelectField } from "../../components/fields";
import { useOptions } from "../../components/options";

const FIELDS = [
  { id: "upload-file", message: "Pick a file" },
  { id: "title", message: "Enter a title" },
  { id: "issued-on", message: "Pick a date" },
  { id: "upload-scheme", message: "Pick a scheme" },
  { id: "upload-semester", message: "Pick a semester" },
] as const;

type FieldId = (typeof FIELDS)[number]["id"];

const pendingFirst = (documents: DocumentRow[]) => [
  ...documents.filter((document) => document.status === "pending"),
  ...documents.filter((document) => document.status !== "pending"),
];

const failureText = (error: unknown) =>
  error instanceof ApiError && error.status === 415
    ? "Use a PDF, PNG or JPG."
    : "Upload failed. Try again.";

export function Documents() {
  const navigate = useNavigate();
  const { options, failed } = useOptions();
  const [documents, setDocuments] = useState<DocumentRow[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [issuedOn, setIssuedOn] = useState("");
  const [scheme, setScheme] = useState("");
  const [semester, setSemester] = useState("");
  const [isSample, setIsSample] = useState(false);
  const [missing, setMissing] = useState<FieldId[]>([]);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");

  useEffect(() => {
    listDocuments().then(
      (list) => setDocuments(pendingFirst(list)),
      () => setLoadFailed(true),
    );
  }, []);

  const filled = (id: FieldId) => setMissing((current) => current.filter((other) => other !== id));
  const messageFor = (id: FieldId) =>
    missing.includes(id) ? FIELDS.find((field) => field.id === id)?.message : undefined;
  const checks = (id: FieldId) => ({
    "aria-invalid": missing.includes(id) ? (true as const) : undefined,
    "aria-describedby": missing.includes(id) ? `${id}-message` : undefined,
  });

  const pick = (next: File | null) => {
    setFile(next);
    if (next) filled("upload-file");
  };

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragging(false);
    pick(event.dataTransfer.files[0] ?? null);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const values: Record<FieldId, unknown> = {
      "upload-file": file,
      title: title.trim(),
      "issued-on": issuedOn,
      "upload-scheme": scheme,
      "upload-semester": semester,
    };
    const empty = FIELDS.map((field) => field.id).filter((id) => !values[id]);
    setMissing(empty);
    if (empty.length > 0 || !file) {
      document.getElementById(empty[0])?.focus();
      return;
    }
    setBusy(true);
    setFailure("");
    try {
      const created = await uploadDocument({
        file,
        title: title.trim(),
        issued_on: issuedOn,
        scheme,
        semester,
        is_sample: isSample,
      });
      navigate(`/admin/documents/${created.id}`);
    } catch (error) {
      setFailure(failureText(error));
      setBusy(false);
    }
  };

  return (
    <AdminPage title="Documents">
      <h1>Documents</h1>
      {failed && <ChoicesError />}
      <form className="card card-tight stack" aria-label="Upload a document" noValidate onSubmit={submit}>
        <div className="field">
          <label
            className="file-drop"
            data-dragging={dragging || undefined}
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={drop}
          >
            <input
              id="upload-file"
              type="file"
              className="visually-hidden"
              aria-label="File"
              accept=".pdf,.png,.jpg,.jpeg"
              {...checks("upload-file")}
              onChange={(event) => pick(event.target.files?.[0] ?? null)}
            />
            <UploadCloud aria-hidden="true" />
            {file ? (
              <>
                <span className="file-name">{file.name}</span>
                <span className="soft">Replace</span>
              </>
            ) : (
              <span className="soft">Drop a PDF or scan, or click to pick</span>
            )}
          </label>
          {messageFor("upload-file") && (
            <FieldError id="upload-file-message">{messageFor("upload-file")}</FieldError>
          )}
        </div>
        <div className="field-row admin-upload-fields">
          <div className="field">
            <label className="label" htmlFor="title">
              Title
            </label>
            <input
              id="title"
              className="input"
              maxLength={200}
              autoComplete="off"
              value={title}
              {...checks("title")}
              onChange={(event) => {
                setTitle(event.target.value);
                filled("title");
              }}
            />
            {messageFor("title") && <FieldError id="title-message">{messageFor("title")}</FieldError>}
          </div>
          <div className="field">
            <label className="label" htmlFor="issued-on">
              Issued on
            </label>
            <input
              id="issued-on"
              type="date"
              className="input"
              value={issuedOn}
              {...checks("issued-on")}
              onChange={(event) => {
                setIssuedOn(event.target.value);
                filled("issued-on");
              }}
            />
            {messageFor("issued-on") && (
              <FieldError id="issued-on-message">{messageFor("issued-on")}</FieldError>
            )}
          </div>
          <SelectField
            id="upload-scheme"
            label="Scheme"
            value={scheme}
            choices={schemeChoices(options)}
            placeholder="Pick"
            error={messageFor("upload-scheme")}
            onChange={(value) => {
              setScheme(value);
              if (value) filled("upload-scheme");
            }}
          />
          <SelectField
            id="upload-semester"
            label="Semester"
            value={semester}
            choices={semesterChoices(options)}
            placeholder="Pick"
            error={messageFor("upload-semester")}
            onChange={(value) => {
              setSemester(value);
              if (value) filled("upload-semester");
            }}
          />
          <label className="field">
            <span>
              <input
                type="checkbox"
                checked={isSample}
                onChange={(event) => setIsSample(event.target.checked)}
              />{" "}
              Sample document
            </span>
          </label>
          <div className="admin-upload-submit">
            <button type="submit" className="pill" disabled={busy}>
              {busy ? "Reading" : "Upload"}
            </button>
          </div>
        </div>
        {failure && (
          <p className="error" role="alert">
            {failure}
          </p>
        )}
      </form>
      {loadFailed && (
        <p className="error" role="alert">
          Documents did not load. Reload the page.
        </p>
      )}
      {!documents && !loadFailed && <Waiting />}
      {documents?.length === 0 && <p className="soft">No documents.</p>}
      {documents && documents.length > 0 && (
        <div className="table-wrap table-cards" role="region" tabIndex={0} aria-label="Uploaded documents">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Title</th>
                <th scope="col">Issued on</th>
                <th scope="col">Status</th>
                <th scope="col" className="num">
                  Pieces
                </th>
                <th scope="col">To check</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((document) => (
                <tr key={document.id}>
                  <th scope="row">
                    <Link to={`/admin/documents/${document.id}`}>{document.title}</Link>
                  </th>
                  <td>{dateInWords(document.issued_on)}</td>
                  <td>
                    <StatusBadge status={document.status} />
                  </td>
                  <td className="num" data-label="Pieces">
                    {document.pieces}
                  </td>
                  {document.to_check > 0 ? (
                    <td data-label="To check">
                      <span className="todo">
                        <AlertCircle aria-hidden="true" />
                        {plural(document.to_check, "cell", "cells")}
                      </span>
                    </td>
                  ) : (
                    <td className="soft" data-label="To check">
                      None
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </AdminPage>
  );
}
