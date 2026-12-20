import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../src/App";
import { block, mockFetch, stream } from "./helpers";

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
    expect(reaction.querySelector("svg")).not.toBeNull();
    expect(reaction.textContent).toBe("");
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

  it("does not turn any other fixed reply into a reaction", async () => {
    mockFetch([
      () => stream([block("fallback", { kind: "greeting", message: "Hello there.", path: "clarify" })]),
    ]);
    openChat();
    await send("hi");
    await screen.findByText("Hello there.");
    expect(screen.queryByRole("img", { name: "Thumbs up" })).toBeNull();
  });
});
