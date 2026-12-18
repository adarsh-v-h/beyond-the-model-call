import { UploadCloud } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { listDocuments, uploadDocument, type DocumentRow } from "../../api/admin";
import {
  AdminPage,
  FieldError,
  SelectField,
  StatusBadge,
  Waiting,
  dateInWords,
  schemeChoices,
  semesterChoices,
  useOptions,
} from "../../components/admin/shared";

type Invalid = "file" | "title" | "issuedOn";

const MESSAGES: Record<Invalid, string> = {
  file: "Pick a file",
  title: "Enter a title",
  issuedOn: "Pick the issue date",
};

export function Documents() {
  const navigate = useNavigate();
  const options = useOptions();
  const [documents, setDocuments] = useState<DocumentRow[] | null>(null);
  const [loadError, setLoadError] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [issuedOn, setIssuedOn] = useState("");
  const [scheme, setScheme] = useState("all");
  const [semester, setSemester] = useState("all");
  const [invalid, setInvalid] = useState<Invalid | null>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const inputs = useRef<Record<Invalid, HTMLInputElement | null>>({
    file: null,
    title: null,
    issuedOn: null,
  });

  useEffect(() => {
    listDocuments().then(setDocuments, (error: Error) => setLoadError(error.message));
  }, []);

  const pick = (next: File | null) => {
    setFile(next);
    if (next) setInvalid((current) => (current === "file" ? null : current));
  };

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragging(false);
    pick(event.dataTransfer.files[0] ?? null);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const missing: Invalid | null = !file
      ? "file"
      : !title.trim()
        ? "title"
        : !issuedOn
          ? "issuedOn"
          : null;
    setInvalid(missing);
    if (missing || !file) {
      inputs.current[missing ?? "file"]?.focus();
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
      });
      navigate(`/admin/documents/${created.id}`);
    } catch (error) {
      setFailure((error as Error).message);
      setBusy(false);
    }
  };

  const describe = (key: Invalid) => (invalid === key ? `${key}-message` : undefined);

  return (
    <AdminPage title="Documents">
      <h1>Documents</h1>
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
              ref={(element) => {
                inputs.current.file = element;
              }}
              type="file"
              className="visually-hidden"
              aria-label="File"
              accept=".pdf,.png,.jpg,.jpeg"
              aria-invalid={invalid === "file" ? true : undefined}
              aria-describedby={describe("file")}
              onChange={(event) => pick(event.target.files?.[0] ?? null)}
            />
            <UploadCloud aria-hidden="true" />
            <span className="soft">Drop a PDF or a scan here, or click to choose</span>
            {file && <span className="file-name">{file.name}</span>}
          </label>
          {invalid === "file" && <FieldError id="file-message">{MESSAGES.file}</FieldError>}
        </div>
        <div className="field-row admin-upload-fields">
          <div className="field">
            <label className="label" htmlFor="title">
              Title
            </label>
            <input
              ref={(element) => {
                inputs.current.title = element;
              }}
              id="title"
              className="input"
              maxLength={200}
              autoComplete="off"
              value={title}
              aria-invalid={invalid === "title" ? true : undefined}
              aria-describedby={describe("title")}
              onChange={(event) => {
                setTitle(event.target.value);
                setInvalid((current) => (current === "title" ? null : current));
              }}
            />
            {invalid === "title" && <FieldError id="title-message">{MESSAGES.title}</FieldError>}
          </div>
          <div className="field">
            <label className="label" htmlFor="issued-on">
              Issued on
            </label>
            <input
              ref={(element) => {
                inputs.current.issuedOn = element;
              }}
              id="issued-on"
              type="date"
              className="input"
              value={issuedOn}
              aria-invalid={invalid === "issuedOn" ? true : undefined}
              aria-describedby={describe("issuedOn")}
              onChange={(event) => {
                setIssuedOn(event.target.value);
                setInvalid((current) => (current === "issuedOn" ? null : current));
              }}
            />
            {invalid === "issuedOn" && (
              <FieldError id="issuedOn-message">{MESSAGES.issuedOn}</FieldError>
            )}
          </div>
          <SelectField
            id="upload-scheme"
            label="Scheme"
            value={scheme}
            choices={schemeChoices(options)}
            onChange={setScheme}
          />
          <SelectField
            id="upload-semester"
            label="Semester"
            value={semester}
            choices={semesterChoices(options)}
            onChange={setSemester}
          />
          <div className="admin-upload-submit">
            <button type="submit" className="pill" disabled={busy}>
              {busy ? "Reading the document" : "Upload"}
            </button>
          </div>
        </div>
        {failure && (
          <p className="error" role="alert">
            {failure}
          </p>
        )}
      </form>
      {loadError && (
        <p className="error" role="alert">
          {loadError}
        </p>
      )}
      {!documents && !loadError && <Waiting />}
      {documents?.length === 0 && <p className="soft">No documents yet.</p>}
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
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </AdminPage>
  );
}
