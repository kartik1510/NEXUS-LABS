import { expect, test } from "@playwright/test";
import path from "node:path";

const fixture = (name: string) => path.join(__dirname, "..", "fixtures", name);
const TINY_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

test("upload a resume, pick a role and read an evidence-backed result", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("See which skills");
  await page.getByRole("link", { name: "Analyze my resume" }).click();
  await expect(page).toHaveURL(/\/analyze$/);

  await page.getByLabel("Resume file").setInputFiles(fixture("synthetic-resume.pdf"));
  await expect(page.getByText("synthetic-resume.pdf")).toBeVisible();
  await expect(page.getByRole("option", { name: "Junior Backend Engineer" })).toBeAttached();
  await page.getByLabel("Role", { exact: true }).selectOption("junior-backend-engineer");
  await page.getByRole("button", { name: "Analyze resume" }).click();

  await expect(page).toHaveURL(/\/results\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { level: 1, name: "Junior Backend Engineer" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Coverage 85 percent", exact: true })).toBeVisible();
  await expect(page.getByText("A missing keyword does not prove a missing skill.")).toBeVisible();
  await expect(page.getByText("A present keyword does not prove proficiency.")).toBeVisible();

  const matched = page.getByRole("region", { name: /^Matched/ });
  await expect(matched.getByRole("heading", { name: "Python" })).toBeVisible();
  await expect(matched.locator("mark").first()).toBeVisible();
  const missing = page.getByRole("region", { name: /^Potentially missing/ });
  await expect(missing.getByRole("heading", { name: "Linux" })).toBeVisible();
  await expect(missing.getByText("No keyword found").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Biggest gaps first" })).toBeVisible();
  // Recommended resources open in a new tab without handing it a reference to this page.
  const external = page.locator('a[target="_blank"]').first();
  await expect(external).toBeVisible();
  await expect(external).toHaveAttribute("rel", /noopener/);
  await expect(external).toHaveAttribute("href", /^https:\/\//);

  // The formula is collapsed until asked for, then shows this result's own numbers.
  const toggle = page.getByRole("button", { name: "How is coverage calculated?" });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.click();
  await expect(page.getByTestId("formula-body")).toContainText("100 ×");

  // A reload in the same tab keeps the result.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Junior Backend Engineer" })).toBeVisible();
});

test("a file of the wrong type is rejected in the browser, before any upload", async ({ page }) => {
  const analysisRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/analyses")) analysisRequests.push(request.url());
  });
  await page.goto("/analyze");

  await page.getByLabel("Resume file").setInputFiles({
    name: "photo.png",
    mimeType: "image/png",
    buffer: TINY_PNG,
  });

  // Scoped to the form: Next.js adds its own empty role="alert" route announcer to every page.
  await expect(page.locator("form").getByRole("alert")).toContainText("not supported");
  await expect(page.getByRole("button", { name: "Analyze resume" })).toBeDisabled();
  expect(analysisRequests).toEqual([]);
});

test("a scanned PDF comes back from the real API as a plain-language message", async ({ page }) => {
  await page.goto("/analyze");
  await page.getByLabel("Resume file").setInputFiles(fixture("scanned.pdf"));
  await page.getByLabel("Role", { exact: true }).selectOption("data-analyst");

  await page.getByRole("button", { name: "Analyze resume" }).click();

  await expect(page.locator("form").getByRole("alert")).toContainText(
    "This PDF looks scanned; export a text version",
  );
  await expect(page).toHaveURL(/\/analyze$/);
  await expect(page.getByRole("button", { name: "Analyze resume" })).toBeEnabled();
});

test("the drop area opens the file picker from the keyboard", async ({ page, isMobile }) => {
  test.skip(isMobile, "keyboard interaction is a desktop concern");
  await page.goto("/analyze");
  const zone = page.getByRole("button", { name: /choose a (different )?file/i });

  await zone.focus();
  const [chooser] = await Promise.all([page.waitForEvent("filechooser"), page.keyboard.press("Enter")]);
  await chooser.setFiles(fixture("synthetic-resume.pdf"));

  await expect(page.getByText("synthetic-resume.pdf")).toBeVisible();
});

test("a result id this browser never saw points the user back to Analyze", async ({ page }) => {
  await page.goto("/results/11111111-1111-4111-8111-111111111111");

  await expect(page.getByText(/find this result/)).toBeVisible();
  await page.getByRole("link", { name: "Analyze a resume" }).click();
  await expect(page).toHaveURL(/\/analyze$/);
});

test("the page fits a phone without sideways scrolling", async ({ page, isMobile }) => {
  test.skip(!isMobile, "only meaningful on the phone project");
  for (const route of ["/", "/analyze"]) {
    await page.goto(route);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, route).toBeLessThanOrEqual(0);
  }
});

const JOB_POSTING =
  "We need a developer with Python, SQL and Docker. Experience with Kubernetes is a plus. No Java required.";

test("analyse against a pasted job description", async ({ page }) => {
  await page.goto("/analyze");
  await page.getByLabel("Resume file").setInputFiles(fixture("synthetic-resume.pdf"));
  await page.getByRole("tab", { name: "Paste a job description" }).click();
  const button = page.getByRole("button", { name: "Analyze resume" });
  await expect(button).toBeDisabled();

  await page.getByLabel("Job description", { exact: true }).fill(JOB_POSTING);
  await button.click();

  await expect(page).toHaveURL(/\/results\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { level: 1, name: "Pasted job description" })).toBeVisible();
  // Python, SQL and Docker are in the resume; Java is negated in the posting, so it is not a
  // requirement at all. Kubernetes has no keyword (its only mention is negated), so it is never
  // "matched"; the AI may still mark it uncertain because of the deployment sentence.
  await expect(page.getByRole("img", { name: "Coverage 75 percent", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Kubernetes" })).toBeVisible();
  const matched = page.getByRole("region", { name: /^Matched/ });
  await expect(matched.getByRole("heading", { name: "Kubernetes" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Java" })).toHaveCount(0);
});

test("a result opens from its link in a fresh browser, and deleting it removes it for good", async ({
  page,
  browser,
}) => {
  await page.goto("/analyze");
  await page.getByLabel("Resume file").setInputFiles(fixture("synthetic-resume.pdf"));
  await page.getByLabel("Role", { exact: true }).selectOption("junior-backend-engineer");
  await page.getByRole("button", { name: "Analyze resume" }).click();
  await expect(page).toHaveURL(/\/results\/[0-9a-f-]{36}$/);
  const resultUrl = page.url();

  // A new context has no sessionStorage, so this result must come from the API.
  const fresh = await browser.newContext();
  const other = await fresh.newPage();
  await other.goto(resultUrl);
  await expect(other.getByRole("heading", { level: 1, name: "Junior Backend Engineer" })).toBeVisible();
  await expect(other.getByRole("img", { name: "Coverage 85 percent", exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Delete this result" }).click();
  await expect(page.getByText(/cannot be undone/)).toBeVisible();
  await page.getByRole("button", { name: "Yes, delete it" }).click();
  await expect(page).toHaveURL(/\/analyze$/);

  // The first fresh tab cached the result in its own sessionStorage when it loaded it; a second
  // fresh context has no copy, so it asks the API, which no longer has the result.
  await fresh.close();
  const third = await browser.newContext();
  const check = await third.newPage();
  await check.goto(resultUrl);
  await expect(check.getByText(/find this result/)).toBeVisible();
  await third.close();
});
