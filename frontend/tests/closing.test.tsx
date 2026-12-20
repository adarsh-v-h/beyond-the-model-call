import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../src/App";
import { askCalls, block, mockFetch, stream } from "./helpers";

function openChat() {
  localStorage.setItem("exam.scheme", "2022");
  localStorage.setItem("exam.semester", "5");
  localStorage.setItem("exam.branch", "CS");
  return render(
    <MemoryRouter initialEntries={["/demo"]}>
      <AppRoutes />
    </MemoryRouter>,
  );
}

async function send(text: string) {
  await screen.findByRole("option", { name: "Computer Science and Engineering" });
  await userEvent.type(screen.getByLabelText("Your question"), text);
  await userEvent.click(screen.getByRole("button", { name: /send/i }));
}

describe("a closing message", () => {
  it("gets a thumbs-up and no reply text", async () => {
    mockFetch([() => stream([block("fallback", { kind: "closing", message: "", path: "clarify" })])]);
    openChat();
    await send("ok thanks bye");
    const reaction = await screen.findByRole("img", { name: "Thumbs up" });
    expect(reaction.textContent).toBe("\u{1F44D}");
    expect(reaction.querySelector("svg")).toBeNull();
    const bubble = screen.getByText("ok thanks bye").closest(".msg-student") as HTMLElement;
    expect(within(bubble).getByRole("img", { name: "Thumbs up" })).toBe(reaction);
    expect(document.querySelector(".msg-fallback")).toBeNull();
    expect(document.querySelector(".msg-answer")).toBeNull();
    expect(screen.queryByRole("button", { name: "Wrong answer?" })).toBeNull();
    expect(screen.getByText("ok thanks bye")).toBeTruthy();
  });

  it("leaves the form ready for the next question", async () => {
    mockFetch([() => stream([block("fallback", { kind: "closing", message: "", path: "clarify" })])]);
    openChat();
    await send("thanks");
    await screen.findByRole("img", { name: "Thumbs up" });
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /send/i })).toHaveProperty("disabled", false),
    );
  });

  it("puts the reaction on the closing message only", async () => {
    mockFetch([
      () => stream([block("fallback", { kind: "greeting", message: "Hello there.", path: "clarify" })]),
      () => stream([block("fallback", { kind: "closing", message: "", path: "clarify" })]),
    ]);
    openChat();
    await send("hi");
    await screen.findByText("Hello there.");
    await userEvent.type(screen.getByLabelText("Your question"), "got it bye");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await screen.findByRole("img", { name: "Thumbs up" });
    expect(screen.getAllByRole("img", { name: "Thumbs up" })).toHaveLength(1);
    const first = screen.getByText("hi").closest(".msg-student") as HTMLElement;
    const second = screen.getByText("got it bye").closest(".msg-student") as HTMLElement;
    expect(within(first).queryByRole("img", { name: "Thumbs up" })).toBeNull();
    expect(within(second).getByRole("img", { name: "Thumbs up" })).toBeTruthy();
  });

  it("does not turn any other fixed reply into a reaction", async () => {
    mockFetch([
      () => stream([block("fallback", { kind: "greeting", message: "Hello there.", path: "clarify" })]),
    ]);
    openChat();
    await send("hi");
    await screen.findByText("Hello there.");
    expect(screen.queryByRole("img", { name: "Thumbs up" })).toBeNull();
  });

  it("sends the last reply along with the next question", async () => {
    const fetchMock = mockFetch([
      () => stream([block("fallback", { kind: "not_found", message: "Sorry, not sure.", path: "fallback" })]),
      () => stream([block("fallback", { kind: "closing", message: "", path: "clarify" })]),
      () => stream([block("fallback", { kind: "greeting", message: "Hello. For example: When is it?", path: "clarify" })]),
      () => stream([block("fallback", { kind: "closing", message: "", path: "clarify" })]),
    ]);
    openChat();
    const body = (index: number) =>
      JSON.parse(String((askCalls(fetchMock)[index]![1] as RequestInit).body));
    const next = async (text: string) => {
      await userEvent.type(screen.getByLabelText("Your question"), text);
      await userEvent.click(screen.getByRole("button", { name: /send/i }));
    };
    await send("is there a dress code");
    await screen.findByText("Sorry, not sure.");
    expect("previous_reply" in body(0)).toBe(false);
    await next("ok thanks");
    await screen.findByRole("img", { name: "Thumbs up" });
    expect(body(1).previous_reply).toBe("Sorry, not sure.");
    await next("hello");
    await screen.findByText("Hello. For example: When is it?");
    expect("previous_reply" in body(2)).toBe(false);
    await next("thanks");
    await waitFor(() => expect(screen.getAllByRole("img", { name: "Thumbs up" })).toHaveLength(2));
    expect("previous_reply" in body(3)).toBe(false);
  });

  it("sends a finished answer's text, at most its last 4000 characters, and nothing after an error", async () => {
    const long = "x".repeat(100) + "y".repeat(4000);
    const fetchMock = mockFetch([
      () =>
        stream([
          block("token", { text: "Rs 500" }),
          block("done", { answer_id: 7, answer: "Rs 500", sources: [], path: "new" }),
        ]),
      () => stream([block("fallback", { kind: "off_topic", message: long, path: "fallback" })]),
      () =>
        stream([
          block("fallback", { kind: "error", message: "The answer service is busy.", path: "error" }),
        ]),
      () => stream([block("fallback", { kind: "greeting", message: "Hello there.", path: "clarify" })]),
    ]);
    openChat();
    const body = (index: number) =>
      JSON.parse(String((askCalls(fetchMock)[index]![1] as RequestInit).body));
    const next = async (text: string) => {
      await userEvent.type(screen.getByLabelText("Your question"), text);
      await userEvent.click(screen.getByRole("button", { name: /send/i }));
    };
    await send("what is the fee");
    await screen.findByText("Rs 500");
    await next("fee");
    await screen.findByText(long);
    expect(body(1).previous_reply).toBe("Rs 500");
    await next("late fee date now");
    await screen.findByText("The answer service is busy.");
    expect(body(2).previous_reply).toBe("y".repeat(4000));
    await next("hi");
    await screen.findByText("Hello there.");
    expect("previous_reply" in body(3)).toBe(false);
  });
});
