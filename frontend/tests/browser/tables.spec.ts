import { expect, test, type Page } from "@playwright/test";
import { OPTIONS } from "../helpers";
import { DATES, TABLES } from "../block-helpers";

const AREA = DATES.area!;

async function picture(page: Page, width: number, height: number) {
  await page.setViewportSize({ width, height });
  await page.setContent(`<body style="margin:0;background:white"><h1>Exam circular</h1></body>`);
  return page.screenshot();
}

async function openReview(page: Page, scratch: Page) {
  const sheet = await picture(scratch, 800, 1131);
  const crop = await picture(scratch, 600, 200);
  await page.route((url) => url.pathname.startsWith("/api/"), (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/options") return route.fulfill({ json: OPTIONS });
    if (path.includes("/pages/")) return route.fulfill({ contentType: "image/png", body: sheet });
    if (path.endsWith("/image")) return route.fulfill({ contentType: "image/png", body: crop });
    return route.fulfill({ json: TABLES });
  });
  await page.goto("/admin/documents/9");
  await expect(page.getByRole("article", { name: "Table: Supplementary dates" })).toBeVisible();
}

const inside = (page: Page, card: string) => page.getByRole("article", { name: card }).getByRole("region");

async function placeOnPicture(page: Page) {
  return page.evaluate(() => {
    const image = document.querySelector<HTMLImageElement>('img[alt^="Page "]')!;
    const box = image.getBoundingClientRect();
    const scale = Math.min(box.width / image.naturalWidth, box.height / image.naturalHeight);
    const width = image.naturalWidth * scale;
    const height = image.naturalHeight * scale;
    const left = box.left + (box.width - width) / 2;
    const top = box.top + (box.height - height) / 2;
    const mark = document.querySelector(".page-mark")!.getBoundingClientRect();
    return [
      (mark.left - left) / width,
      (mark.top - top) / height,
      (mark.right - left) / width,
      (mark.bottom - top) / height,
    ].map((part) => Math.round(part * 1000));
  });
}

for (const size of [
  { width: 1360, height: 900 },
  { width: 1360, height: 640 },
  { width: 390, height: 844 },
]) {
  test(`the review of a table fits a screen of ${size.width} by ${size.height}`, async ({ page, context }) => {
    await page.setViewportSize(size);
    await openReview(page, await context.newPage());

    await test.step("the outline lies on the table in the picture", async () => {
      await page.getByText("Supplementary dates", { exact: true }).click();
      const place = await placeOnPicture(page);
      place.forEach((part, i) => expect(Math.abs(part - AREA[i]!)).toBeLessThanOrEqual(6));
    });

    await test.step("the whole editor is in view when it opens", async () => {
      const joined = inside(page, "Table: Exam timetable").getByRole("button", { name: /13-01-2027/ });
      await joined.click();
      const form = page.getByRole("button", { name: "Split into 3 and empty the rest" });
      const label = page.getByText("Date, row 1", { exact: true });
      await expect(async () => {
        const nav = (await page.locator("header.nav").boundingBox())!;
        const bar = (await page.locator(".approve-bar").boundingBox())!;
        const top = (await label.boundingBox())!;
        const bottom = (await form.boundingBox())!;
        expect(top.y).toBeGreaterThanOrEqual(nav.y + nav.height);
        expect(bottom.y + bottom.height).toBeLessThanOrEqual(bar.y);
      }).toPass({ timeout: 2000 });
      await page.getByRole("button", { name: "Cancel" }).click();
    });

    await test.step("a joined cell can be clicked anywhere", async () => {
      const joined = inside(page, "Table: Exam timetable").getByRole("button", { name: /13-01-2027/ });
      const [button, cell] = await joined.evaluate((one) => [
        one.getBoundingClientRect().height,
        one.closest("td")!.getBoundingClientRect().height,
      ]);
      expect(cell! - button!).toBeLessThanOrEqual(2);
    });

    await test.step("the page does not scroll sideways", async () => {
      const wider = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(wider).toBeLessThanOrEqual(0);
    });
  });
}
