import path from "path";
import { expect, test } from "@playwright/test";

const sampleResumePath = path.resolve(
  __dirname,
  "../../backend/tests/fixtures/sample.txt"
);

test("complete 13-step resume optimization workflow end-to-end", async ({ page }) => {
  // 0. Register a new account cleanly before entering the authenticated workspace
  await page.goto("/");
  await page.getByRole("button", { name: /^Create Account$/i }).click();
  await page.locator("#auth-full-name").fill("Alex Rivera E2E");
  await page.locator("#auth-email").fill("alex.e2e@example.com");
  await page.locator("#auth-password").fill("StrongE2EPassword123!");
  await page.locator('form button[type="submit"]').click();
  await expect(page.getByRole("button", { name: /New Project/i })).toBeVisible();

  // 1. Create project and open workspace
  await page.getByRole("button", { name: /New Project/i }).click();
  await page.locator("#project-title").fill("E2E Full Workflow");
  await page.locator("#target-role").fill("Staff Python Engineer");
  await page.getByRole("button", { name: /^Create Project$/i }).click();

  await expect(page.getByRole("heading", { name: "E2E Full Workflow" })).toBeVisible();
  await page.getByRole("link", { name: /Open Workspace/i }).first().click();

  await expect(page).toHaveURL(/\/projects\/.+/);
  await expect(page.getByRole("heading", { name: "E2E Full Workflow" })).toBeVisible();

  // 2. Upload resume
  await page.locator('input[aria-label="Choose resume file"]').setInputFiles(sampleResumePath);
  await expect(page.getByText(/Resume uploaded and initial text extracted/i)).toBeVisible();

  // 3. Inspect/edit parsed content
  await page.getByLabel("Full Name").fill("Alex Rivera E2E");
  await page.getByRole("button", { name: /Save Changes/i }).click();
  await expect(page.getByText(/Extracted resume edits saved/i)).toBeVisible();

  // 4. Open Analysis section & run analysis (triggers Privacy Disclosure Modal on first AI action)
  await page.getByRole("button", { name: /Continue to Analysis/i }).first().click();
  await page.getByRole("button", { name: /^Run Analysis$/i }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: /I Understand & Continue/i }).click();
  await expect(page.getByText(/Quantified Latency Improvement/i)).toBeVisible();

  // 5. Open Score section & generate critic score
  await page.getByRole("button", { name: /Continue to Score/i }).first().click();
  await page.getByRole("button", { name: /Generate Critic Score/i }).click();
  await expect(page.getByText(/ATS Compatibility/i).first()).toBeVisible();

  // 6. Open Feedback section & generate/answer feedback questions
  await page.getByRole("button", { name: /Continue to Feedback/i }).first().click();
  await page.getByRole("button", { name: /Generate Questions/i }).click();
  await expect(page.getByText(/How many engineers did you mentor/i)).toBeVisible();
  await page
    .getByPlaceholder(/Provide verified details/i)
    .first()
    .fill("Mentored 4 backend engineers during the Redis migration.");
  await page.getByRole("button", { name: /Save & Generate Proposals/i }).click();

  // 7. Approve improvement proposal
  await expect(page.getByText(/Summary lacks peak traffic metric/i)).toBeVisible();
  await page.getByRole("button", { name: /^Approve$/i }).first().click();
  await page.getByRole("button", { name: /Save Proposal Decisions/i }).click();

  // 8. Open Job Match section, add optional job description & run matching
  await page.getByRole("button", { name: /Continue to Job Match/i }).first().click();
  await page
    .getByLabel("Job Description Text")
    .fill(
      "Looking for Staff Python Engineer skilled in FastAPI, PostgreSQL, Redis, and Kubernetes."
    );
  await page.getByRole("button", { name: /Add Pasted JD/i }).click();
  await expect(page.getByRole("button", { name: /Analyze & Match JD/i })).toBeVisible();
  await page.getByRole("button", { name: /Analyze & Match JD/i }).click();
  await expect(page.getByText("86/100", { exact: true })).toBeVisible();

  // 9. Open Rewrite section & generate rewritten resume
  await page.getByRole("button", { name: /Continue to Rewrite/i }).first().click();
  await page.getByRole("button", { name: /Generate Rewritten Resume/i }).click();
  await expect(page.getByText(/Clear senior scale positioning/i)).toBeVisible();

  // 10. Edit Markdown content and approve resume
  const mdEditor = page.getByLabel("Editable Canonical Markdown");
  const currentMd = await mdEditor.inputValue();
  await mdEditor.fill(currentMd.replace("15,000+ req/s", "18,000+ req/s"));
  await page.getByRole("button", { name: /Save Edits/i }).click();
  await expect(page.getByText(/Markdown edits synced and saved/i)).toBeVisible();

  await page.getByRole("button", { name: /Approve Resume for PDF Export/i }).click();
  await expect(page.getByRole("button", { name: /Approved for PDF/i })).toBeVisible();

  // 11. Open Export PDF section, select template and generate PDF (verify QA pass)
  await page.getByRole("button", { name: /Continue to Export PDF/i }).first().click();
  await page.getByRole("button", { name: /Modern Technical/i }).click();
  await page.getByRole("button", { name: /Generate PDF/i }).click();
  await expect(page.getByText("QA: passed", { exact: true })).toBeVisible();

  // 12. Open Final Eval section & inspect score comparison
  await page.getByRole("button", { name: /Continue to Final Eval/i }).first().click();
  await page.getByRole("button", { name: /Run Final Evaluation/i }).click();
  await expect(page.getByText(/vs Original/i)).toBeVisible();
  await expect(page.getByText(/does not guarantee interviews/i)).toBeVisible();

  // 13. Download .pdf and .md outputs, then test project deletion
  await page.getByRole("button", { name: /Previous: Export PDF/i }).click();
  const [pdfDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Download PDF" }).click(),
  ]);
  expect(pdfDownload.suggestedFilename()).toContain(".pdf");

  const [mdDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Download .md" }).click(),
  ]);
  expect(mdDownload.suggestedFilename()).toContain(".md");

  await page.getByRole("link", { name: /All Projects/i }).click();
  await expect(page).toHaveURL("/");
  await page.getByRole("button", { name: "Delete E2E Full Workflow" }).click();
  await page.getByRole("button", { name: /Delete Permanently/i }).click();
  await expect(page.getByRole("heading", { name: "E2E Full Workflow" })).toHaveCount(0);
});
