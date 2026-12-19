import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../src/App";
import { OPTIONS, askCalls, block, json, liveStream, mockFetch, stream } from "./helpers";

const NO_CHOICES = "Could not load the choices. Reload the page.";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>,
  );
}

function setProfile(scheme = "2022", semester = "5", branch = "CS") {
  localStorage.setItem("exam.scheme", scheme);
  localStorage.setItem("exam.semester", semester);
  localStorage.setItem("exam.branch", branch);
}

function askBody(fetchMock: ReturnType<typeof mockFetch>, index: number) {
  const call = askCalls(fetchMock)[index];
  if (!call) throw new Error(`no ask call ${index}`);
  return JSON.parse(String((call[1] as RequestInit).body));
}

function select(label: string) {
  return screen.getByLabelText(label) as HTMLSelectElement;
}

const ANSWER = () =>
  stream([
    block("token", { text: "Rs 5" }),
    block("token", { text: "00\nSource: 1" }),
    block("done", {
      answer_id: 7,
      answer: "Rs 500",
      sources: [
        { title: "Fees circular", issued_on: "2026-12-01", page_no: 2 },
        { title: "Notice", issued_on: null, page_no: null },
      ],
      path: "new",
    }),
  ]);

describe("landing", () => {
  it("shows the pitch and links to the demo", () => {
    renderAt("/");
    expect(
      screen.getByRole("heading", { level: 1, name: "Exam answers, straight from the circular." }),
    ).toBeTruthy();
    const demoLinks = screen.getAllByRole("link", { name: "Take a demo" });
    expect(demoLinks.length).toBe(1);
    for (const link of demoLinks) expect(link.getAttribute("href")).toBe("/demo");
    expect(screen.getByText("College project. Not an official exam service.")).toBeTruthy();
    expect(screen.getByText("Sample")).toBeTruthy();
    expect(screen.getByText("Your branch comes first.")).toBeTruthy();
    const footer = screen.getByRole("contentinfo");
    expect(within(footer).getByRole("link", { name: "Admin" }).getAttribute("href")).toBe("/admin");
  });

  it("shows a not found page for unknown paths", () => {
    renderAt("/nowhere");
    expect(screen.getByText("Page not found")).toBeTruthy();
    expect(screen.getByRole("link", { name: "exam help" }).getAttribute("href")).toBe("/");
    expect(screen.getByRole("link", { name: /home/i }).getAttribute("href")).toBe("/");
  });
});

describe("chat profile", () => {
  it("loads the choices, restores the saved profile and saves changes", async () => {
    mockFetch([]);
    setProfile("2022", "5", "CS");
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    expect(select("Scheme").value).toBe("2022");
    expect(select("Semester").value).toBe("5");
    expect(select("Branch").value).toBe("CS");
    expect(within(select("Semester")).getByRole("option", { name: "Semester 5" })).toBeTruthy();
    expect(screen.queryByText(NO_CHOICES)).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    await userEvent.selectOptions(select("Branch"), "EC");
    expect(localStorage.getItem("exam.branch")).toBe("EC");
  });

  it("points to the first missing choice instead of sending", async () => {
    const fetchMock = mockFetch([]);
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "When is my exam?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    expect(document.activeElement).toBe(select("Scheme"));
    expect(screen.getByText("Pick a scheme")).toBeTruthy();
    expect(select("Scheme").getAttribute("aria-invalid")).toBe("true");

    await userEvent.selectOptions(select("Scheme"), "2022");
    await userEvent.selectOptions(select("Semester"), "5");
    expect(screen.queryByText("Pick a scheme")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    expect(document.activeElement).toBe(select("Branch"));
    expect(screen.getByText("Pick a branch")).toBeTruthy();
    expect(askCalls(fetchMock).length).toBe(0);
  });

  it("asks for the profile in the lead line only while a choice is empty", async () => {
    mockFetch([]);
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    expect(screen.getByText("Answers depend on scheme, semester and branch.")).toBeTruthy();
    expect(screen.queryByText(/Pick your scheme/)).toBeNull();
    await userEvent.selectOptions(select("Scheme"), "2022");
    await userEvent.selectOptions(select("Semester"), "5");
    expect(screen.getByText("Answers depend on scheme, semester and branch.")).toBeTruthy();
    await userEvent.selectOptions(select("Branch"), "CS");
    expect(screen.queryByText("Answers depend on scheme, semester and branch.")).toBeNull();
  });

  it("folds the profile into one line after the first question and opens it on Change", async () => {
    const fetchMock = mockFetch([ANSWER, ANSWER, ANSWER, ANSWER]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    expect(screen.queryByRole("button", { name: "Change" })).toBeNull();
    await userEvent.type(screen.getByLabelText("Your question"), "What is the late fee?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    const log = screen.getByRole("log");
    await within(log).findByText("Rs 500");
    expect(screen.queryByLabelText("Scheme")).toBeNull();
    expect(screen.getByText("2022 · Semester 5 · CS")).toBeTruthy();
    expect(within(log).queryByText("Scheme 2022, semester 5, CS")).toBeNull();

    await userEvent.type(screen.getByLabelText("Your question"), "And the exam fee?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await waitFor(() => expect(within(log).getAllByText("Rs 500").length).toBe(2));
    expect(within(log).queryByText(/^Scheme 2022/)).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(select("Scheme").value).toBe("2022");
    expect(document.activeElement).toBe(select("Scheme"));
    await userEvent.selectOptions(select("Branch"), "EC");
    expect(select("Scheme")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Change" })).toBeNull();
    await userEvent.type(screen.getByLabelText("Your question"), "And for EC?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await waitFor(() => expect(within(log).getAllByText("Rs 500").length).toBe(3));
    expect(within(log).getByText("Scheme 2022, semester 5, EC")).toBeTruthy();
    expect(screen.queryByLabelText("Scheme")).toBeNull();
    expect(screen.getByText("2022 · Semester 5 · EC")).toBeTruthy();
    expect(askBody(fetchMock, 2).branch).toBe("EC");

    await userEvent.type(screen.getByLabelText("Your question"), "And the revaluation fee?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await waitFor(() => expect(within(log).getAllByText("Rs 500").length).toBe(4));
    expect(within(log).getAllByText("Scheme 2022, semester 5, EC").length).toBe(1);
  });

  it("drops a saved choice that is no longer offered and keeps the others", async () => {
    mockFetch([]);
    setProfile("2019", "5", "CS");
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await waitFor(() => expect(localStorage.getItem("exam.scheme")).toBe(""));
    expect(select("Scheme").value).toBe("");
    expect(select("Semester").value).toBe("5");
    expect(select("Branch").value).toBe("CS");
    expect(localStorage.getItem("exam.semester")).toBe("5");
    expect(localStorage.getItem("exam.branch")).toBe("CS");
    await userEvent.click(screen.getByRole("button", { name: "When is the BCS501 exam?" }));
    expect(screen.getByText("Pick a scheme")).toBeTruthy();
  });

  it("shows the dropdowns again when a saved choice is dropped after the first question", async () => {
    const fetchMock = mockFetch([ANSWER, ANSWER]);
    const answering = fetchMock.getMockImplementation()!;
    let arrive!: () => void;
    const late = new Promise<Response>((resolve) => {
      arrive = () => resolve(json(OPTIONS));
    });
    fetchMock.mockImplementation(async (input, init) =>
      String(input) === "/api/options" ? late : answering(input, init),
    );
    setProfile("2019", "5", "CS");
    renderAt("/demo");
    await userEvent.click(screen.getByRole("button", { name: "When is the BCS501 exam?" }));
    await screen.findByText("Rs 500");
    expect(screen.queryByLabelText("Scheme")).toBeNull();
    arrive();
    expect(((await screen.findByLabelText("Scheme")) as HTMLSelectElement).value).toBe("");
    expect(select("Semester").value).toBe("5");
    await userEvent.type(screen.getByLabelText("Your question"), "And the fee?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    expect(screen.getByText("Pick a scheme")).toBeTruthy();
    expect(document.activeElement).toBe(select("Scheme"));
    expect(askCalls(fetchMock).length).toBe(1);
    await userEvent.selectOptions(select("Scheme"), "2022");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await waitFor(() => expect(askCalls(fetchMock).length).toBe(2));
    expect(askBody(fetchMock, 1)).toMatchObject({ scheme: "2022", question: "And the fee?" });
  });

  it.each([
    ["the server fails", async () => json({ detail: "down" }, 500)],
    ["the network is down", async () => Promise.reject(new TypeError("Failed to fetch"))],
  ])("says so when %s and still asks with the saved profile", async (_, loadOptions) => {
    const fetchMock = mockFetch([ANSWER]);
    const answering = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) =>
      String(input) === "/api/options" ? loadOptions() : answering(input, init),
    );
    setProfile("2022", "5", "CS");
    renderAt("/demo");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe(NO_CHOICES);
    expect(alert.classList.contains("error")).toBe(true);
    expect(alert.querySelector("svg")).toBeTruthy();
    expect(localStorage.getItem("exam.scheme")).toBe("2022");
    expect(localStorage.getItem("exam.semester")).toBe("5");
    expect(localStorage.getItem("exam.branch")).toBe("CS");
    await userEvent.click(screen.getByRole("button", { name: "When is the BCS501 exam?" }));
    await screen.findByText("Rs 500");
    expect(askBody(fetchMock, 0)).toMatchObject({ scheme: "2022", semester: 5, branch: "CS" });
  });

  it("does nothing for a blank question", async () => {
    const fetchMock = mockFetch([]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "   ");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    expect(askCalls(fetchMock).length).toBe(0);
  });
});

describe("chat answers", () => {
  it("streams an answer, shows its sources and hides the samples", async () => {
    const fetchMock = mockFetch([ANSWER]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    expect(screen.getByRole("button", { name: "When is the BCS501 exam?" })).toBeTruthy();
    const input = screen.getByLabelText("Your question") as HTMLInputElement;
    await userEvent.type(input, "What is the late fee?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));

    const log = screen.getByRole("log");
    expect(log.getAttribute("aria-live")).toBe("polite");
    await within(log).findByText("Rs 500");
    expect(within(log).getByText("What is the late fee?")).toBeTruthy();
    expect(within(log).getByText("Source: Fees circular, page 2; Notice")).toBeTruthy();
    expect(within(log).queryByText(/Source: 1/)).toBeNull();
    expect(input.value).toBe("");
    expect(screen.queryByRole("button", { name: "When is the BCS501 exam?" })).toBeNull();
    expect(askCalls(fetchMock).length).toBe(1);
    expect(askBody(fetchMock, 0)).toEqual({
      question: "What is the late fee?",
      scheme: "2022",
      semester: 5,
      branch: "CS",
    });
  });

  it("shows tokens while streaming and blocks Send until the end", async () => {
    const live = liveStream();
    mockFetch([() => live.response]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "What is the late fee?");
    const send = screen.getByRole("button", { name: /send/i }) as HTMLButtonElement;
    await userEvent.click(send);
    live.send(block("token", { text: "Rs 5" }));
    await within(screen.getByRole("log")).findByText("Rs 5");
    expect(send.disabled).toBe(true);
    live.send(block("done", { answer_id: null, answer: "Rs 500", sources: [], path: "new" }));
    live.close();
    await screen.findByText("Rs 500");
    await waitFor(() => expect(send.disabled).toBe(false));
  });

  it("reports a wrong answer once", async () => {
    const fetchMock = mockFetch([ANSWER], (url) => {
      if (url === "/api/answers/7/report") return json({ reports: 1 });
      throw new Error(`unexpected ${url}`);
    });
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "What is the late fee?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    const report = await screen.findByRole("button", { name: "Wrong answer?" });
    expect(screen.getByText("Wrong answer?")).toBeTruthy();
    await userEvent.click(report);
    await screen.findByText("Reported");
    expect(screen.queryByRole("button", { name: "Wrong answer?" })).toBeNull();
    const reports = fetchMock.mock.calls.filter(([u]) => String(u) === "/api/answers/7/report");
    expect(reports.length).toBe(1);
  });

  it("says when a report fails and lets the student try again", async () => {
    let tries = 0;
    const fetchMock = mockFetch([ANSWER], (url) => {
      if (url !== "/api/answers/7/report") throw new Error(`unexpected ${url}`);
      tries += 1;
      return tries === 1 ? json({ detail: "boom" }, 500) : json({ reports: 1 });
    });
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "What is the late fee?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await userEvent.click(await screen.findByRole("button", { name: "Wrong answer?" }));
    await screen.findByText("Not reported. Try again.");
    const again = screen.getByRole("button", { name: "Wrong answer?" }) as HTMLButtonElement;
    expect(again.disabled).toBe(false);
    await userEvent.click(again);
    await screen.findByText("Reported");
    expect(screen.queryByText("Not reported. Try again.")).toBeNull();
    const reports = fetchMock.mock.calls.filter(([u]) => String(u) === "/api/answers/7/report");
    expect(reports.length).toBe(2);
  });

  it("shows no report button for an unsaved answer", async () => {
    mockFetch([
      () =>
        stream([block("done", { answer_id: null, answer: "Maybe.", sources: [], path: "new" })]),
    ]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.click(screen.getByRole("button", { name: "When is the BCS501 exam?" }));
    await screen.findByText("Maybe.");
    expect(screen.queryByRole("button", { name: "Wrong answer?" })).toBeNull();
  });

  it("asks a sample question when its chip is clicked", async () => {
    const fetchMock = mockFetch([ANSWER]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.click(
      screen.getByRole("button", { name: "Can I take a calculator into the exam hall?" }),
    );
    await screen.findByText("Rs 500");
    expect(askBody(fetchMock, 0).question).toBe("Can I take a calculator into the exam hall?");
  });

  it("shows the fallback message", async () => {
    mockFetch([
      () =>
        stream([
          block("fallback", {
            kind: "not_found",
            message: "I could not find this in the exam documents. Ask the exam section.",
            path: "fallback",
          }),
        ]),
    ]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "Who won the cricket match?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await screen.findByText(
      "I could not find this in the exam documents. Ask the exam section.",
    );
  });

  it("sends a long question whole, so the server can answer it", async () => {
    const message = "Please shorten your question to under 500 characters.";
    const fetchMock = mockFetch([
      () => stream([block("fallback", { kind: "too_long", message, path: "clarify" })]),
    ]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    const long = "When is the exam ".repeat(40).trim();
    await userEvent.click(screen.getByLabelText("Your question"));
    await userEvent.paste(long);
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await screen.findByText(message);
    expect(askBody(fetchMock, 0).question).toBe(long);
  });

  it("shows the server's reason when the question itself is refused", async () => {
    mockFetch([
      () => json({ detail: "unknown branch" }, 422),
      () => new Response("", { status: 422 }),
      () => json({ detail: "not now" }, 409),
    ]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "First question here");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await screen.findByText("unknown branch");
    await userEvent.type(screen.getByLabelText("Your question"), "Second question here");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await screen.findByText("Something went wrong. Try again.");
    await userEvent.type(screen.getByLabelText("Your question"), "Third question here");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await screen.findByText("not now");
  });

  it("says something went wrong when the request fails or the stream stops", async () => {
    mockFetch([
      () => json({ detail: "boom" }, 500),
      () => stream([block("token", { text: "Hal" })]),
      () => {
        throw new TypeError("Failed to fetch");
      },
    ]);
    setProfile();
    renderAt("/demo");
    await screen.findByRole("option", { name: "Computer Science and Engineering" });
    await userEvent.type(screen.getByLabelText("Your question"), "First question here");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await screen.findByText("Something went wrong. Try again.");
    await userEvent.type(screen.getByLabelText("Your question"), "Second question here");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await waitFor(() =>
      expect(screen.getAllByText("Something went wrong. Try again.").length).toBe(2),
    );
    await userEvent.type(screen.getByLabelText("Your question"), "Third question here");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await waitFor(() =>
      expect(screen.getAllByText("Something went wrong. Try again.").length).toBe(3),
    );
  });
});
