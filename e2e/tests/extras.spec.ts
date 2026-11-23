import { expect, test } from "@playwright/test";
import path from "node:path";

const fixture = (name: string) => path.join(__dirname, "..", "fixtures", name);

async function analyse(page: import("@playwright/test").Page) {
  await page.goto("/analyze");
  await page.getByLabel("Resume file").setInputFiles(fixture("synthetic-resume.pdf"));
  await page.getByLabel("Role", { exact: true }).selectOption("junior-backend-engineer");
  await page.getByRole("button", { name: "Analyze resume" }).click();
  await expect(page).toHaveURL(/\/results\/[0-9a-f-]{36}$/);
}

test("the result carries a roadmap, a category chart and a what-if answer", async ({ page }) => {
  await analyse(page);

  // The roadmap is the first tab, and it lists the gaps in the order to learn them.
  await expect(page.getByRole("tab", { name: "Roadmap" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  const roadmap = page.getByRole("tabpanel").getByRole("listitem");
  await expect(roadmap).toHaveCount(3); // agile, ci-cd and linux: the three gaps
  await expect(page.getByRole("tabpanel").getByText("Linux", { exact: true })).toBeVisible();

  // The other tab holds the tips about the resume itself.
  await page.getByRole("tab", { name: "Resume tips" }).click();
  await expect(page.getByRole("tab", { name: "Resume tips" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByRole("tabpanel")).toContainText("words");

  // The category chart is the same coverage, split by the kind of skill.
  await expect(page.getByRole("img", { name: "Coverage by category" })).toBeVisible();

  // The what-if answer comes from the server, so it is the number the result itself would show.
  await page.getByLabel("What if I add").selectOption("linux");
  await page.getByRole("button", { name: "Show the new score" }).click();
  await expect(page.getByText(/Add Linux: 85 to 90/)).toBeVisible();
});

test("the result can be taken away as a PDF", async ({ page }) => {
  await analyse(page);

  const link = page.getByRole("link", { name: "Download PDF" });
  await expect(link).toHaveAttribute("href", /\/analyses\/[0-9a-f-]{36}\/pdf$/);
  await expect(link).toHaveAttribute("download", /.*/);
});

test("the analyze page compares the resume with every role", async ({ page }) => {
  await page.goto("/analyze");
  await page.getByLabel("Resume file").setInputFiles(fixture("synthetic-resume.pdf"));

  await page.getByRole("button", { name: "Compare with every role" }).click();

  const roles = page
    .getByRole("region", { name: "How does this resume fit the other roles?" })
    .getByRole("listitem");
  await expect(roles.first()).toContainText("Junior Backend Engineer");
  await expect(roles.first()).toContainText("85");
});
