import { expect, test } from "@playwright/test";
import { AxeBuilder } from "@axe-core/playwright";

const url = process.env.WIZARD_URL ?? "";

test("from the installer's link to the first page", async ({ page }) => {
  expect(url, "WIZARD_URL is the link install.sh --web printed").toContain("#");
  const code = url.split("#")[1];
  // The code opens the wizard and later the first account, and the wizard
  // has no HTTPS: it must never be in a request before the account is made.
  const leaks: string[] = [];
  let watching = true;
  page.on("request", (request) => {
    const sent = [request.url().split("#")[0], request.postData() ?? "", JSON.stringify(request.headers())].join("\n");
    if (watching && sent.includes(code)) leaks.push(request.url());
  });
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const accessible = async () => {
    await page.waitForLoadState("networkidle");
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
  };
  const next = page.getByRole("button", { name: "Continue" });

  // A wrong code opens nothing.
  await page.goto(url.replace(code, "0".repeat(32)));
  await expect(page.getByText("That is not the code from the terminal.")).toBeVisible();
  await page.getByLabel("Setup code").fill(code);
  await next.click();

  await expect(page.getByRole("heading", { name: "Let's set up DocuWaves" })).toBeVisible();
  await expect(page.getByText("Free", { exact: true })).toBeVisible();
  await accessible();
  await next.click();

  // A name that cannot exist: said once, not in the way of continuing.
  await page.getByLabel("Domain", { exact: true }).fill("not a domain");
  await next.click();
  await expect(page.getByText("That does not look like a domain.")).toBeVisible();
  await page.getByLabel("Domain", { exact: true }).fill("https://Docs.Example.invalid/path");
  await next.click();
  await expect(page.getByText("docs.example.invalid has no DNS entry yet.")).toBeVisible();
  await accessible();
  await page.getByLabel("Without a domain for now").check();
  await next.click();

  // A content remote needs a working key; the address is turned into SSH.
  await page.getByLabel("Also push to GitHub, GitLab or another service").check();
  await page.getByLabel("Address of the repository").fill("https://github.com/docuwaves-example/docs");
  await page.getByRole("button", { name: "Create key" }).click();
  await expect(page.getByText(/^ssh-ed25519 /)).toBeVisible();
  await expect(page.getByLabel("Address of the repository")).toHaveValue("git@github.com:docuwaves-example/docs.git");
  await expect(page.getByRole("link", { name: "Open the key page" })).toHaveAttribute(
    "href",
    "https://github.com/docuwaves-example/docs/settings/keys/new",
  );
  await accessible();
  await next.click();
  await expect(page.getByText("Test the connection before you continue.")).toBeVisible();
  // Or a Git server of one's own, installed along with DocuWaves.
  await page.getByLabel("Also in my own Git server").check();
  await expect(page.getByText("on port 3000")).toBeVisible();
  await accessible();
  await next.click();

  await expect(page.getByRole("heading", { name: "Backups and updates" })).toBeVisible();
  await accessible();
  // A reload carries on where it was, or at the content step when that one
  // has something to check again.
  await page.reload();
  await expect(page.getByRole("heading", { name: "Keep a copy of your content?" })).toBeVisible();
  await expect(page.getByLabel("Also in my own Git server")).toBeChecked();
  await next.click();
  await expect(page.getByRole("heading", { name: "Backups and updates" })).toBeVisible();
  await next.click();
  await expect(page.getByRole("heading", { name: "Ready to install" })).toBeVisible();
  await expect(page.getByText("On this server, with Forgejo")).toBeVisible();
  await accessible();
  await page.getByRole("button", { name: "Install now" }).click();

  // The installer works, the wizard hands its port to Caddy, and the page
  // finds DocuWaves behind the same address.
  await expect(page.getByRole("heading", { name: "DocuWaves is running" })).toBeVisible({ timeout: 240_000 });
  await expect(page.getByText("Forgejo is ready, too")).toBeVisible();
  await accessible();
  await page.screenshot({ path: test.info().outputPath("done.png") });
  const forgejo = await page.context().newPage();
  await forgejo.goto((await page.getByRole("link", { name: /:3000$/ }).getAttribute("href")) ?? "");
  await expect(forgejo.locator("input[name=user_name]")).toBeVisible();
  await forgejo.close();
  expect(leaks).toEqual([]);
  watching = false;
  await page.getByRole("link", { name: "Create my account" }).click();

  await expect(page.getByText("Create the first admin account.")).toBeVisible();
  await expect(page.getByLabel("Setup code")).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("account.png") });
  await accessible();
  await page.getByLabel("Username").fill("test-wizard");
  await page.getByLabel("Password").fill("wizard-e2e-password");
  await page.getByRole("button", { name: "Set up" }).click();

  await page.getByLabel("Site name").fill("Widget Docs");
  await page.getByText("Forest", { exact: true }).click();
  await page.screenshot({ path: test.info().outputPath("look.png") });
  await accessible();
  await next.click();
  await expect(page.getByText("Where would you like to start?")).toBeVisible();
  expect(page.url()).not.toContain(code);
  await page.screenshot({ path: test.info().outputPath("start.png") });
  await accessible();
  await page.getByRole("button", { name: "Create my first project" }).click();
  await page.getByLabel("Project name").fill("Handbook");
  await page.getByRole("button", { name: "Finish" }).click();

  await expect(page).toHaveURL(/\/admin\/content\/handbook\/getting-started\?page=welcome$/);
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("Welcome");
  await expect(page).toHaveTitle(/Widget Docs/);
  expect(errors).toEqual([]);
});
