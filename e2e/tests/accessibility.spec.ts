import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const fixture = (name: string) => path.join(__dirname, "..", "fixtures", name);
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function scan(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  // A readable failure message: rule, impact and the offending elements.
  return violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

async function openResult(page: Page) {
  await page.goto("/analyze");
  await page.getByLabel("Resume file").setInputFiles(fixture("synthetic-resume.pdf"));
  await page.getByLabel("Role", { exact: true }).selectOption("junior-backend-engineer");
  await page.getByRole("button", { name: "Analyze resume" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Junior Backend Engineer" })).toBeVisible();
}

test("Home has no WCAG 2.2 AA violations", async ({ page }) => {
  await page.goto("/");
  await page.waitForTimeout(1600); // let the one-off highlighter animation finish before checking contrast
  expect(await scan(page)).toEqual([]);
});

test("Analyze has no WCAG 2.2 AA violations, including its error and tab states", async ({ page }) => {
  await page.goto("/analyze");
  expect(await scan(page)).toEqual([]);

  await page.getByRole("tab", { name: "Paste a job description" }).click();
  expect(await scan(page)).toEqual([]);

  await page.getByLabel("Resume file").setInputFiles({ name: "x.png", mimeType: "image/png", buffer: Buffer.from("x") });
  await expect(page.locator("form").getByRole("alert")).toBeVisible();
  expect(await scan(page)).toEqual([]);
});

test("Results has no WCAG 2.2 AA violations, with the formula open and the delete prompt showing", async ({ page }) => {
  await openResult(page);
  expect(await scan(page)).toEqual([]);

  await page.getByRole("button", { name: "How is coverage calculated?" }).click();
  await page.getByRole("button", { name: "Delete this result" }).click();
  expect(await scan(page)).toEqual([]);
});

test("the Results page can be used with the keyboard alone", async ({ page, isMobile }) => {
  test.skip(isMobile, "keyboard interaction is a desktop concern");
  await openResult(page);

  const toggle = page.getByRole("button", { name: "How is coverage calculated?" });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
});
