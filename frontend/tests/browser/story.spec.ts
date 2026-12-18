import { expect, test, type Page } from "@playwright/test";

const TITLE = "Late fee notice";
const QUESTION = "What is the late fee at the counter?";
const ANSWER = "The late fee is Rs 500.";
const SOURCE = `Source: ${TITLE}, page 1`;

async function notice(page: Page) {
  await page.setContent(`<p>${ANSWER} Pay the late fee at the counter.</p>`);
  const buffer = await page.pdf({ format: "A4" });
  return { name: "notice.pdf", mimeType: "application/pdf", buffer };
}

async function ask(page: Page) {
  await page.goto("/");
  await page.getByRole("link", { name: "Take a demo" }).click();
  await page.getByLabel("Scheme").selectOption("2022");
  await page.getByLabel("Semester").selectOption("5");
  await page.getByLabel("Branch").selectOption("CS");
  await page.getByLabel("Your question").fill(QUESTION);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("2022 · Semester 5 · CS")).toBeVisible();
}

async function openDocument(page: Page) {
  await page.goto("/admin");
  await page.getByRole("link", { name: TITLE }).click();
  await expect(page.getByRole("heading", { level: 1, name: TITLE })).toBeVisible();
}

test("a notice goes from upload to answer, and stops answering when it is withdrawn", async ({ page, context }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const file = await notice(await context.newPage());

  await test.step("with no documents the student is told so", async () => {
    await ask(page);
    await expect(page.getByText("no documents", { exact: false })).toBeVisible();
  });

  await test.step("the admin uploads, labels and approves a notice", async () => {
    await page.goto("/admin");
    await page.getByLabel("File").setInputFiles(file);
    await page.getByLabel("Title").fill(TITLE);
    await page.getByLabel("Issued on").fill("2026-12-01");
    await page.getByLabel("Scheme").selectOption("2022");
    await page.getByLabel("Semester").selectOption("all");
    await page.getByRole("button", { name: "Upload" }).click();
    await expect(page.getByRole("heading", { level: 1, name: TITLE })).toBeVisible();
    const image = page.getByRole("img", { name: `Page 1 of ${TITLE}` });
    await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
    const approve = page.getByRole("button", { name: "Approve" });
    await expect(approve).toBeDisabled();
    await page.getByRole("link", { name: "1 piece to fix" }).click();
    const piece = page.getByRole("article", { name: "Piece 1" });
    await expect(piece).toBeFocused();
    const text = piece.getByLabel("Text");
    const original = await text.inputValue();
    await text.fill(`${original}\n`.repeat(40));
    await page.evaluate(() => window.scrollTo(0, 0));
    const actions = await piece.getByRole("group", { name: "Action" }).boundingBox();
    const bar = await approve.boundingBox();
    expect(actions!.y + actions!.height).toBeLessThanOrEqual(bar!.y);
    await text.fill(original);
    await expect(piece.getByRole("button", { name: "Save changes" })).toHaveCount(0);
    await piece.getByLabel("Branch").selectOption("all");
    await piece.getByLabel("Category").selectOption("Registration and fees");
    await piece.getByRole("button", { name: "Save changes" }).click();
    await approve.click();
    await expect(page.getByText("Approved.", { exact: true })).toBeVisible();
  });

  await test.step("the student gets the answer with its source and reports it", async () => {
    await ask(page);
    await expect(page.getByText(ANSWER)).toBeVisible();
    await expect(page.getByText(SOURCE)).toBeVisible();
    await page.getByRole("button", { name: "Wrong answer?" }).click();
    await expect(page.getByText("Reported", { exact: true })).toBeVisible();
  });

  await test.step("the admin clears both question lists", async () => {
    await page.goto("/admin/questions");
    const answer = page.getByRole("article", { name: QUESTION });
    await expect(answer.getByText("1 report")).toBeVisible();
    await answer.getByRole("button", { name: "Mark correct" }).click();
    await expect(page.getByRole("heading", { name: "Reported answers 0" })).toBeVisible();
    await page.getByRole("button", { name: `Done: ${QUESTION}` }).click();
    await expect(page.getByRole("heading", { name: "Unanswered 0" })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: "Unanswered 0" })).toBeVisible();
  });

  await test.step("a withdrawn notice no longer answers", async () => {
    await openDocument(page);
    await page.getByRole("button", { name: "Withdraw" }).click();
    await page.getByRole("button", { name: "Withdraw document" }).click();
    await expect(page.getByText("Withdrawn.")).toBeVisible();
    await ask(page);
    await expect(page.getByText("no documents", { exact: false })).toBeVisible();
    await expect(page.getByText(ANSWER)).toHaveCount(0);
  });

  await test.step("a restored notice answers again only after a new approval", async () => {
    await openDocument(page);
    await page.getByRole("button", { name: "Restore" }).click();
    await expect(page.getByText("Back in review. Approve it again to use it.")).toBeVisible();
    await ask(page);
    await expect(page.getByText("no documents", { exact: false })).toBeVisible();
    await openDocument(page);
    await page.getByRole("button", { name: "Approve" }).click();
    await expect(page.getByText("Approved.", { exact: true })).toBeVisible();
    await ask(page);
    await expect(page.getByText(ANSWER)).toBeVisible();
    await expect(page.getByText(SOURCE)).toBeVisible();
  });

  expect(errors).toEqual([]);
});
