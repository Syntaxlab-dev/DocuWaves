import { expect, test, type Page } from "@playwright/test";
import { AxeBuilder } from "@axe-core/playwright";

/**
 * The path a new operator takes: set the instance up, sign in, write a
 * page, publish it, and find it on the public site. One instance for the
 * whole file (e2e/serve.sh), so each test starts where the last one ended.
 */

const ADMIN = { username: "admin", password: "e2e-password-123" };

/** Console errors and uncaught exceptions, collected per test: a panel
 *  that renders but throws on the way is a failure here too. */
function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(`${message.text()} ${message.location().url}`);
  });
  return errors;
}

async function signIn(page: Page) {
  await page.goto("/admin");
  await page.getByLabel("Username").fill(ADMIN.username);
  await page.getByLabel("Password").fill(ADMIN.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Log out" })).toBeVisible();
  // The admin opens on the overview; the content has its own address.
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Projects and pages" }).click();
  await expect(page.getByRole("heading", { name: "Overview", level: 1 })).toHaveCount(0);
}

/** Opens one area of the settings: they are one entry in the navigation
 *  that unfolds, not ten of them side by side. */
async function openSettings(page: Page, name: string) {
  const nav = page.getByRole("navigation", { name: "Admin" });
  await nav.getByRole("link", { name: "Settings", exact: true }).click();
  await nav.getByRole("link", { name, exact: true }).click();
}

const SETTINGS = ["Branding", "Accounts", "API tokens", "Diagnostics", "Log", "Import", "Account"];

test.describe.configure({ mode: "serial" });

test("a fresh instance asks for the first admin", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/admin");
  await expect(page.getByText("Create the first admin account.")).toBeVisible();
  await page.getByLabel("Username").fill(ADMIN.username);
  await page.getByLabel("Password").fill(ADMIN.password);
  await page.getByRole("button", { name: "Set up" }).click();
  // The rest of the first run is optional; e2e/installer.e2e.ts goes through it.
  await expect(page.getByText("What is your documentation called?")).toBeVisible();
  await page.getByRole("button", { name: "Skip" }).click();
  await page.getByRole("button", { name: "Look around first" }).click();
  await expect(page.getByRole("button", { name: "Log out" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("a wrong password is refused, the right one signs in", async ({ page }) => {
  await page.goto("/admin");
  await page.getByLabel("Username").fill(ADMIN.username);
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Incorrect username or password.")).toBeVisible();
  await signIn(page);
});

test("a project, a category and a published page", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  await page.getByRole("heading", { name: "Projects" }).locator("..").getByRole("button").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Handbook");
  await page.getByRole("textbox", { name: "Description" }).fill("Everything about the product.");
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByText("Handbook", { exact: true }).click();
  await page.getByRole("heading", { name: "Categories" }).locator("..").getByRole("button").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Getting started");
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByRole("button", { name: "Getting started" }).click();
  await page.getByRole("heading", { name: "Pages" }).locator("..").getByRole("button").first().click();
  await page.getByRole("textbox", { name: "Title" }).fill("Installing the widget");
  await page.getByRole("button", { name: "Markdown" }).click();
  await page.locator("textarea").first().fill("Unpack the widget and plug it in.\n\n## Checking it works\n\nThe light turns green.\n");
  await page.getByRole("button", { name: "Draft" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "History" })).toBeEnabled();
  expect(errors).toEqual([]);
});

test("the page is on the public site", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/");
  // With one project, the homepage is that project's page.
  await expect(page.getByText("Everything about the product.")).toBeVisible();
  await page.getByRole("link", { name: /^Getting started/ }).click();
  await page.getByRole("link", { name: /Installing the widget/ }).first().click();
  await expect(page).toHaveURL(/\/p\/handbook\/pages\/installing-the-widget$/);
  await expect(page.getByRole("heading", { name: "Installing the widget" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Checking it works" })).toBeVisible();
  await expect(page.getByText("The light turns green.")).toBeVisible();
  const feed = page.getByRole("link", { name: "Subscribe via RSS" });
  await expect(feed).toHaveAttribute("href", "/p/handbook/pages/installing-the-widget/feed.xml");
  expect((await page.request.get("/p/handbook/pages/installing-the-widget/feed.xml")).status()).toBe(200);
  expect(errors).toEqual([]);
});

test("search finds it", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Search…" }).click();
  const quick = page.getByRole("dialog", { name: "Quick search" });
  await quick.getByRole("combobox").fill("green light");
  await expect(quick.getByRole("option", { name: /Installing the widget/ })).toBeVisible();
  await quick.getByRole("button", { name: /All results/ }).click();
  await expect(page.getByRole("heading", { name: "Search results" })).toBeVisible();
  const hit = page.getByRole("link", { name: /Installing the widget/ });
  // The word stands in a section, and the hit leads there.
  await expect(hit).toHaveAttribute("href", "/p/handbook/pages/installing-the-widget#checking-it-works");
  await expect(hit.locator("mark").first()).toBeVisible();

  // Narrowed to the project, and widened again in one click.
  await page.goto("/search?q=green+light&project=handbook");
  await expect(page.getByLabel("Project")).toHaveValue("handbook");
  await expect(page.getByRole("link", { name: /Installing the widget/ })).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page).toHaveURL(/\/search\?q=green\+light$/);
  await expect(page.getByRole("link", { name: /Installing the widget/ })).toBeVisible();
});

test("a glossary term explains itself on the page", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  const status = await page.evaluate(async () => {
    const r = await fetch("/api/admin/glossary", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project: "handbook", version: "", text: "Plug: The connector on the cable.\n" }),
    });
    return r.status;
  });
  expect(status).toBe(200);
  await page.goto("/p/handbook/pages/installing-the-widget");
  const term = page.locator(".glossary-term", { hasText: "plug" });
  await expect(term).toHaveCount(1);
  await term.hover();
  await expect(page.locator(".glossary-tip")).toContainText("The connector on the cable.");
  await page.goto("/p/handbook/glossary");
  await expect(page.getByRole("heading", { name: "Glossary" })).toBeVisible();
  await expect(page.getByText("The connector on the cable.")).toBeVisible();
  expect(errors).toEqual([]);
});

test("the search widget works on another site", async ({ browser, baseURL }) => {
  const context = await browser.newContext();
  const page = await context.newPage();
  // Another origin embedding the widget: this instance under "localhost"
  // while the widget comes from 127.0.0.1. Both real loopback answers, so
  // Chrome's private-network rule (which a mocked page would trip) stays out.
  await page.goto(baseURL!.replace("127.0.0.1", "localhost") + "/robots.txt");
  await page.evaluate((src) => {
    const tag = document.createElement("script");
    tag.src = src;
    tag.dataset.project = "handbook";
    tag.dataset.newTab = "off";
    document.body.append(tag);
  }, `${baseURL}/widget.js`);
  await page.getByRole("button", { name: /Search the docs/ }).click();
  await page.getByRole("combobox", { name: "Search the docs" }).fill("widget");
  const hit = page.getByRole("option", { name: /Installing the widget/ });
  await expect(hit).toBeVisible();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(`${baseURL}/p/handbook/pages/installing-the-widget`);
  await context.close();
});

test("a saved project can be read offline", async ({ browser }) => {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = watchErrors(page);
  await page.goto("/p/handbook");
  // The service worker takes over this page only once it is active.
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  await page.getByRole("button", { name: "Download" }).click();
  await page.getByRole("button", { name: "Save for offline reading" }).click();
  await expect(page.getByRole("button", { name: "Update the offline copy" })).toBeVisible({ timeout: 30_000 });
  expect(errors).toEqual([]);

  await context.setOffline(true);
  await page.goto("/p/handbook/pages/installing-the-widget");
  await expect(page.getByText("You are offline.")).toBeVisible();
  await expect(page.locator(".markdown-body")).toContainText("plug");
  await context.close();
});

async function openPageInEditor(page: Page, title: string) {
  await signIn(page);
  await page.getByRole("button", { name: "Handbook" }).click();
  await page.getByRole("button", { name: "Getting started" }).click();
  await page.getByRole("button", { name: title }).first().click();
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue(title);
}

test("renaming a page keeps its old address working", async ({ page }) => {
  await openPageInEditor(page, "Installing the widget");
  await page.getByRole("textbox", { name: "Title" }).fill("Setting up the widget");
  await page.getByRole("button", { name: "Save" }).click();
  // Waits for the save itself: the button is only disabled WHILE saving,
  // which a fast save can finish before anyone looks.
  await expect(page.getByRole("status").filter({ hasText: /^Saved / })).toBeVisible();
  await expect
    .poll(async () => (await page.request.get("/api/public/projects/handbook/pages/installing-the-widget", { maxRedirects: 0 })).status())
    .toBe(301);

  await page.goto("/p/handbook/pages/installing-the-widget");
  await expect(page).toHaveURL(/\/p\/handbook\/pages\/setting-up-the-widget$/);
  await expect(page.getByRole("heading", { name: "Setting up the widget" })).toBeVisible();
});

test("an unpublished page leaves the public site", async ({ page, request }) => {
  await openPageInEditor(page, "Setting up the widget");
  await page.getByRole("button", { name: "Published" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Draft" })).toBeVisible();
  // Waits for the save itself: the button is only disabled WHILE saving,
  // which a fast save can finish before anyone looks.
  await expect(page.getByRole("status").filter({ hasText: /^Saved / })).toBeVisible();

  // A reader without a session: the editor's own browser may still see drafts.
  // Polled, because the button flips before the server has written the file.
  await expect
    .poll(async () => (await request.get("/api/public/projects/handbook/pages/setting-up-the-widget", { maxRedirects: 0 })).status())
    .toBe(404);
});

test("a draft can be scheduled and unscheduled", async ({ page }) => {
  const errors = watchErrors(page);
  await openPageInEditor(page, "Setting up the widget");
  await page.getByRole("button", { name: "Schedule publishing" }).click();
  await page.getByLabel("Publish on").fill("2031-03-01T09:30");
  await page.getByRole("button", { name: "Schedule", exact: true }).click();
  await expect(page.getByText(/Goes live on .*2031.* \(scheduled by admin\)/)).toBeVisible();
  await page.getByRole("button", { name: "Unschedule" }).click();
  await expect(page.getByRole("button", { name: "Schedule publishing" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("pages are published together from the list", async ({ page, request }) => {
  const errors = watchErrors(page);
  await signIn(page);
  await page.getByRole("button", { name: "Handbook" }).click();
  await page.getByRole("button", { name: "Getting started" }).click();
  await page.getByRole("checkbox", { name: "Select “Setting up the widget”" }).check();
  const toolbar = page.getByRole("toolbar", { name: "Bulk actions" });
  await expect(toolbar.getByText("1 selected")).toBeVisible();
  await toolbar.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(toolbar).toHaveCount(0);
  await expect
    .poll(async () => (await request.get("/api/public/projects/handbook/pages/setting-up-the-widget")).status())
    .toBe(200);
  expect(errors).toEqual([]);
});

test("text is replaced across the project", async ({ page, request }) => {
  const errors = watchErrors(page);
  await signIn(page);
  await page.getByRole("button", { name: "Handbook" }).click();
  await page.getByRole("button", { name: "Tools" }).click();
  await page.getByRole("button", { name: "Search and replace" }).click();
  await page.getByRole("textbox", { name: "Find" }).fill("light turns green");
  await page.getByRole("textbox", { name: "Replace with" }).fill("lamp turns blue");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByText("1 matches on 1 pages.")).toBeVisible();
  await page.getByRole("button", { name: "Replace in 1 pages" }).click();
  await expect(page.getByText("Replaced 1 occurrences on 1 pages.")).toBeVisible();
  await expect
    .poll(async () => (await (await request.get("/api/public/projects/handbook/pages/setting-up-the-widget")).json()).page?.markdown_content)
    .toContain("The lamp turns blue.");
  expect(errors).toEqual([]);
});

test("every admin panel opens without an error", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  const nav = page.getByRole("navigation", { name: "Admin" });
  for (const name of ["Approvals", "Activity", "Insights", "Quality", "Settings", ...SETTINGS]) {
    if (SETTINGS.includes(name)) await openSettings(page, name);
    else await nav.getByRole("link", { name, exact: true }).click();
    // Every area opens under a heading of its own; seeing exactly that one
    // means it rendered.
    await expect(page.locator("main").getByRole("heading", { level: 1 })).toHaveCount(1);
    await expect(nav.getByRole("link", { name, exact: true })).toHaveAttribute("aria-current", "page");
    await page.waitForLoadState("networkidle");
  }
  expect(errors).toEqual([]);
});

test("a read-only account gets Write in one project", async ({ page, browser }) => {
  const errors = watchErrors(page);
  await signIn(page);
  const made = await page.request.post("/api/admin/users", {
    data: { username: "petra", password: "petra-password-123", role: "viewer" },
  });
  expect(made.status()).toBe(201);
  await openSettings(page, "Accounts");
  await page.getByRole("button", { name: "Permissions per project" }).click();
  await page.getByRole("combobox", { name: "Permission in Handbook" }).selectOption("editor");
  await expect(page.getByText("1 project exception(s)")).toBeVisible();
  expect(errors).toEqual([]);

  // Petra, in a browser of her own: the editor is writable in Handbook.
  const context = await browser.newContext();
  const petra = await context.newPage();
  await petra.goto("/admin");
  await petra.getByLabel("Username").fill("petra");
  await petra.getByLabel("Password").fill("petra-password-123");
  await petra.getByRole("button", { name: "Sign in" }).click();
  await petra.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Projects and pages" }).click();
  await petra.getByText("Handbook", { exact: true }).click();
  await expect(petra.getByRole("heading", { name: "Categories" })).toBeVisible();
  await expect(petra.getByText("Your account can read this project but not change it.")).toHaveCount(0);
  await expect(petra.getByText("Your account can read the admin area but not change anything.")).toHaveCount(0);
  // ...and creating a project, which is instance-wide, is still refused.
  const origin = new URL(petra.url()).origin;
  const refused = await petra.request.post("/api/admin/projects", { data: { name: "Elsewhere" }, headers: { Origin: origin } });
  expect(refused.status()).toBe(403);
  expect((await refused.json()).detail).toMatch(/single projects only/);
  await context.close();
});

test("a screenshot is pixelated in the image editor", async ({ page }) => {
  const errors = watchErrors(page);
  await openPageInEditor(page, "Setting up the widget");
  // A real PNG, drawn in the browser: half white, half black.
  const dataUrl = await page.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 240;
    c.height = 120;
    const ctx = c.getContext("2d")!;
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, 240, 120);
    ctx.fillStyle = "#000";
    ctx.fillRect(120, 0, 120, 120);
    return c.toDataURL("image/png");
  });
  await page.locator('input[type="file"][accept*=".png"]').setInputFiles({
    name: "secret-shot.png",
    mimeType: "image/png",
    buffer: Buffer.from(dataUrl.split(",")[1], "base64"),
  });
  await expect(page.getByTitle("secret-shot.png")).toBeVisible();

  await page.getByTitle("secret-shot.png").locator("..").getByRole("button", { name: "Edit" }).click();
  const dialog = page.getByRole("dialog", { name: "Edit image" });
  await dialog.getByRole("radio", { name: "Pixelate" }).click();
  const canvas = dialog.getByLabel("The image being edited", { exact: false });
  const box = (await canvas.boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.7, box.y + box.height * 0.8, { steps: 5 });
  await page.mouse.up();
  await dialog.getByRole("radio", { name: "Crop" }).click();
  await page.mouse.move(box.x + 2, box.y + 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height - 2, { steps: 5 });
  await page.mouse.up();
  await expect(dialog.getByText(/^1\d\d × 1\d\d px/)).toBeVisible();
  await dialog.getByRole("button", { name: "Save as a copy and insert" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByTitle("secret-shot-edited.png")).toBeVisible();
  expect(errors).toEqual([]);
});

test("a reviewer comments on a passage", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  await page.getByRole("heading", { name: "Projects" }).locator("..").getByRole("button").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Policies");
  await page.getByLabel("Approval required").check();
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByText("Policies", { exact: true }).click();
  await page.getByRole("heading", { name: "Categories" }).locator("..").getByRole("button").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Rules");
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByRole("button", { name: "Rules" }).click();
  await page.getByRole("heading", { name: "Pages" }).locator("..").getByRole("button").first().click();
  await page.getByRole("textbox", { name: "Title" }).fill("Holidays");
  await page.getByRole("button", { name: "Markdown" }).click();
  const area = page.locator("textarea").first();
  await area.fill("Everyone gets thirty days off. Ask your lead first.\n");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "History" })).toBeEnabled();

  // Select a passage in the Markdown editor, then comment on it.
  await area.evaluate((el: HTMLTextAreaElement) => {
    el.focus();
    const at = el.value.indexOf("thirty days");
    el.setSelectionRange(at, at + "thirty days".length);
  });
  await page.getByRole("button", { name: "Comment on selection" }).click();
  await page.getByLabel("What should change here?").fill("It is twenty-eight.");
  await page.getByRole("button", { name: "Comment", exact: true }).click();
  const item = page.getByRole("listitem").filter({ hasText: "It is twenty-eight." });
  await expect(item).toBeVisible();
  await expect(item.getByText("thirty days", { exact: true })).toBeVisible();
  await expect(page.getByText("Comments (1 open)")).toBeVisible();

  await item.getByRole("button", { name: "Done" }).click();
  await expect(page.getByText("Comments (0 open)")).toBeVisible();
  await page.getByRole("button", { name: "Show 1 done" }).click();
  await expect(page.getByText("done by admin")).toBeVisible();
  expect(errors).toEqual([]);
});

test("a category nests inside another", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  await page.getByRole("button", { name: "Handbook" }).click();
  await page.getByRole("heading", { name: "Categories" }).locator("..").getByRole("button").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Wiring");
  await page.getByLabel("Inside").selectOption({ label: "Getting started" });
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByRole("button", { name: "Wiring" }).click();
  await page.getByRole("heading", { name: "Pages" }).locator("..").getByRole("button").first().click();
  await page.getByRole("textbox", { name: "Title" }).fill("Mains connection");
  await page.getByRole("button", { name: "Markdown" }).click();
  await page.locator("textarea").first().fill("Use the supplied cable.\n");
  await page.getByRole("button", { name: "Draft" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "History" })).toBeEnabled();

  // The project shows only its top level; the subsection is a tile inside.
  await page.goto("/p/handbook");
  // A tile counts what is under it, subsection included.
  await expect(page.getByRole("link", { name: /^Getting started 2 Pages/ })).toBeVisible();
  await expect(page.locator("main").getByRole("link", { name: /^Wiring \d/ })).toHaveCount(0);
  await page.goto("/p/handbook/c/getting-started");
  await page.locator("main").getByRole("link", { name: /^Wiring \d/ }).click();
  await expect(page).toHaveURL(/\/p\/handbook\/c\/wiring$/);
  await expect(page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("link", { name: "Getting started" })).toBeVisible();
  await page.getByRole("link", { name: "Mains connection" }).first().click();
  await expect(page.getByRole("heading", { name: "Mains connection" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("the admin opens on an overview that leads to the work", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Overview" }).click();
  await expect(page.getByRole("heading", { name: "Overview", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Recently edited" })).toBeVisible();
  // A page edited earlier in this run opens straight in the editor.
  await page.getByRole("heading", { name: "Recently edited" }).locator("../..").getByRole("button").first().click();
  await expect(page).toHaveURL(/\/admin\/content\/handbook\/[^?]+\?page=/);
  await expect(page.getByRole("button", { name: "Save" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("deleting asks in the app, and a page can be brought back", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  await page.getByRole("button", { name: "Handbook" }).click();
  const cats = page.getByRole("heading", { name: "Categories" }).locator("../..");
  await page.getByRole("heading", { name: "Categories" }).locator("..").getByRole("button").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Scratch");
  await page.getByRole("button", { name: "Save" }).click();
  await cats.getByRole("button", { name: "Scratch" }).click();
  await expect(page.getByText("This category has no pages yet.")).toBeVisible();
  await page.getByRole("heading", { name: "Pages" }).locator("..").getByRole("button").first().click();
  await page.getByRole("textbox", { name: "Title" }).fill("Temporary");
  await page.getByRole("button", { name: "Markdown" }).click();
  await page.locator("textarea").first().fill("Gone soon.\n");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "History" })).toBeEnabled();

  // A page goes at once, with a few seconds to take it back. (The editor
  // has the width to itself; the path above leads back to the list.)
  await page.getByRole("navigation", { name: "Path" }).getByRole("button", { name: "Scratch" }).click();
  const pages = page.getByRole("heading", { name: "Pages" }).locator("../..");
  const row = pages.locator("div.group").filter({ hasText: "Temporary" });
  await row.hover();
  await row.getByRole("button", { name: "Delete" }).click();
  await expect(row).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(row).toHaveCount(1);
  // The delete is only sent once the Undo window closes. Wait for that
  // request to finish rather than for a fixed time: a reload while it is
  // still in flight aborts it in the browser, while the server goes on
  // committing it, and what the steps below see then depends on which of
  // the two wins.
  const deleted = page.waitForResponse(
    (r) => r.request().method() === "DELETE" && /\/api\/admin\/pages\/\d+$/.test(r.url()),
    { timeout: 15_000 },
  );
  await row.hover();
  await row.getByRole("button", { name: "Delete" }).click();
  await expect(row).toHaveCount(0);
  expect((await deleted).ok()).toBe(true);
  // The address keeps the selection: a reload lands in the same category.
  await expect(page).toHaveURL(/\/admin\/content\/handbook\/scratch$/);
  await page.reload();
  await expect(page.getByText("This category has no pages yet.")).toBeVisible();
  const crumbs = page.getByRole("navigation", { name: "Path" });
  await expect(crumbs.getByText("Scratch")).toHaveAttribute("aria-current", "page");
  // A breadcrumb steps up, and Back steps down again.
  await crumbs.getByRole("button", { name: "Handbook" }).click();
  await expect(page).toHaveURL(/\/admin\/content\/handbook$/);
  await expect(page.getByText("This category has no pages yet.")).toHaveCount(0);
  await page.goBack();
  await expect(page).toHaveURL(/\/admin\/content\/handbook\/scratch$/);
  await expect(crumbs.getByText("Scratch")).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("This category has no pages yet.")).toBeVisible();

  // A category asks first, in a dialog of the app's own.
  const category = cats.locator("div.group").filter({ has: page.getByRole("button", { name: "Scratch" }) });
  await category.hover();
  await category.getByRole("button", { name: "More" }).click();
  await category.getByRole("button", { name: "Delete" }).click();
  const dialog = page.getByRole("alertdialog", { name: 'Delete the category "Scratch"?' });
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(cats.getByRole("button", { name: "Scratch" })).toBeVisible();
  await category.hover();
  await category.getByRole("button", { name: "More" }).click();
  await category.getByRole("button", { name: "Delete" }).click();
  await dialog.getByRole("button", { name: "Delete" }).click();
  await expect(cats.getByRole("button", { name: "Scratch" })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a reader picks a larger text, and it stays", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/p/handbook/c/wiring");
  await page.locator("main").getByRole("link", { name: /^Mains connection/ }).first().click();
  await page.getByRole("button", { name: "Text display" }).click();
  await page.getByRole("button", { name: "Large", exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("data-reader-size", "l");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-reader-size", "l");
  await page.getByRole("button", { name: "Text display" }).click();
  await expect(page.getByRole("button", { name: "Large", exact: true })).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});

test("the home page searches, and names a category's first pages", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("searchbox", { name: "What are you looking for?" }).fill("green light");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/search\?q=green%20light$/);
  await expect(page.getByRole("heading", { name: "Search results" })).toBeVisible();
  // One click from the home page to a page, past its category.
  await page.goto("/");
  // (Which page comes first depends on what the tests above added.)
  const first = page.locator("main .grid li a[href*='/pages/']").first();
  const href = await first.getAttribute("href");
  await first.click();
  await expect(page).toHaveURL(new RegExp(`${href}$`));
  await expect(page.locator("main h1")).toBeVisible();
});

test("on a phone the contents open as a drawer, and a 404 suggests pages", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/p/handbook/pages/installing-the-widget");
  const contents = page.getByRole("navigation", { name: "Contents" });
  await expect(contents).toBeHidden();
  await page.getByRole("button", { name: "Contents" }).click();
  await expect(contents.getByRole("searchbox", { name: "Search…" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(contents).toBeHidden();
  await page.getByRole("button", { name: "Contents" }).click();
  await contents.getByRole("link", { name: "Mains connection" }).click();
  await expect(page).toHaveURL(/\/pages\/mains-connection$/);
  await expect(contents).toBeHidden();

  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/p/handbook/pages/instaling-the-widget");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  // (A test above renamed it to "Setting up the widget".)
  await page.getByRole("link", { name: /the widget/ }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: /the widget/ })).toBeVisible();
});

test("a reader's bookmarks and recent pages come back in the quick search", async ({ page }) => {
  await page.goto("/p/handbook/pages/mains-connection");
  await expect(page.getByRole("heading", { level: 1, name: "Mains connection" })).toBeVisible();
  await page.getByRole("button", { name: "Bookmark" }).click();
  await expect(page.getByRole("button", { name: "Bookmark" })).toHaveAttribute("aria-pressed", "true");
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your bookmarks" })).toBeVisible();
  await page.keyboard.press("Control+k");
  const dialog = page.getByRole("dialog", { name: "Quick search" });
  await dialog.getByRole("option", { name: /Mains connection/ }).click();
  await expect(page).toHaveURL(/\/pages\/mains-connection$/);
  // "?" opens the overview of shortcuts, Escape closes it.
  await page.locator("main h1").click();
  await page.keyboard.press("?");
  await expect(page.getByRole("dialog", { name: "Keyboard shortcuts" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Keyboard shortcuts" })).toBeHidden();
});

test("an announcement set in the admin shows until a reader closes it", async ({ page }) => {
  await signIn(page);
  await openSettings(page, "Branding");
  await page.getByRole("textbox", { name: "Announcement text" }).fill("Maintenance on Friday");
  // .last(): the first "Save" is the one drawn inside the header preview.
  await page.getByRole("button", { name: "Save" }).last().click();
  await expect(page.getByText("Branding saved")).toBeVisible();
  await page.goto("/");
  await expect(page.getByText("Maintenance on Friday")).toBeVisible();
  await expect(page.getByRole("contentinfo").getByRole("link", { name: "DocuWaves" })).toBeVisible();
  await page.getByRole("button", { name: "Close announcement" }).click();
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText("Maintenance on Friday")).toHaveCount(0);
});

test("a ready-made theme sets the look of the public site in one click", async ({ page }) => {
  await signIn(page);
  await openSettings(page, "Branding");
  await page.getByRole("button", { name: "Graphite" }).click();
  await expect(page.getByRole("button", { name: "Sharp" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("textbox", { name: "Custom CSS" }).fill(".markdown-body h1 { letter-spacing: 1px; }");
  await page.getByRole("button", { name: "Save" }).last().click();
  await expect(page.getByText("Branding saved")).toBeVisible();
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-header", "accent");
  await expect(page.locator("html")).toHaveAttribute("data-radius", "sharp");
  await expect(page.locator("style#docuwaves-custom-css")).toHaveCount(1);
  // The admin area never gets the custom CSS.
  await page.goto("/admin");
  await expect(page.locator("style#docuwaves-custom-css")).toHaveCount(0);
});

test("the Markdown editor shows its preview alongside, and full screen hides the rest", async ({ page }) => {
  await signIn(page);
  await page.getByText("Handbook", { exact: true }).click();
  await page.getByRole("button", { name: "Getting started" }).click();
  await page.getByRole("heading", { name: "Pages" }).locator("..").getByRole("button").first().click();
  await page.getByRole("textbox", { name: "Title" }).fill("Split view");
  await page.getByRole("button", { name: "Markdown" }).click();
  await page.getByRole("button", { name: "Text and preview side by side" }).click();
  await page.locator("textarea").first().fill("## Seen on the right\n\nWhile typing.\n");
  await expect(page.getByTestId("split-preview").getByRole("heading", { name: "Seen on the right" })).toBeVisible();
  await page.getByRole("button", { name: "Full-screen writing" }).click();
  await expect(page.locator(".editor-focus")).toHaveCount(1);
  await expect(page.getByTestId("split-preview")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".editor-focus")).toHaveCount(0);
});

test("a slash opens the block menu, and a selection gets its own format bar", async ({ page }) => {
  await signIn(page);
  await page.getByText("Handbook", { exact: true }).click();
  await page.getByRole("button", { name: "Getting started" }).click();
  await page.getByRole("heading", { name: "Pages" }).locator("..").getByRole("button").first().click();
  await page.getByRole("textbox", { name: "Title" }).fill("Slash menu");
  const editor = page.locator(".visual-editor .ProseMirror");
  await editor.click();
  await page.keyboard.type("Wiring the panel.");
  await page.keyboard.press("Enter");
  await page.keyboard.type("/note");
  await expect(page.getByRole("listbox", { name: "Insert a block" }).getByRole("option").first()).toHaveText("Note");
  await page.keyboard.press("Enter");
  await page.keyboard.type("Power off first.");
  await expect(page.getByRole("listbox", { name: "Insert a block" })).toHaveCount(0);
  await editor.locator("p").first().dblclick({ position: { x: 10, y: 8 } });
  await page.getByRole("toolbar", { name: "Format the selection" }).getByRole("button", { name: "Bold" }).click();
  await page.getByRole("button", { name: "Markdown" }).click();
  const markdown = await page.locator("textarea").first().inputValue();
  expect(markdown).toContain("**Wiring**");
  expect(markdown).toContain("> [!NOTE]\n> Power off first.");
});

test("an open page has its properties in a column beside the text", async ({ page }) => {
  await signIn(page);
  await page.getByText("Handbook", { exact: true }).click();
  await page.getByRole("button", { name: "Getting started" }).click();
  // (Renamed by a test above.)
  await page.getByText("Setting up the widget").first().click();
  const props = page.getByRole("complementary", { name: "Page properties" });
  await expect(props.getByRole("combobox", { name: "Category" })).toBeVisible();
  await expect(props.getByRole("button", { name: "See earlier versions" })).toBeVisible();
  // The project and category columns step aside while a page is open.
  await expect(page.getByRole("heading", { name: "Categories" })).toHaveCount(0);
  await page.getByRole("button", { name: "Page properties" }).click();
  await expect(props).toBeHidden();
  await page.getByRole("button", { name: "Page properties" }).click();
  await expect(props).toBeVisible();
});

test("categories and pages are sorted and moved by dragging", async ({ page }) => {
  await signIn(page);
  await page.getByText("Handbook", { exact: true }).click();
  await page.getByRole("heading", { name: "Categories" }).locator("..").getByRole("button").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Later");
  await page.getByRole("button", { name: "Save" }).click();
  const rows = page.locator("[data-category-row]");
  await expect(rows.first()).toHaveAttribute("data-category-row", "getting-started");
  // A sibling dropped on the upper half of another goes before it.
  await page.locator('[data-category-row="later"]').dragTo(page.locator('[data-category-row="getting-started"]'), {
    targetPosition: { x: 20, y: 2 },
  });
  await expect(rows.first()).toHaveAttribute("data-category-row", "later");
  // A page dropped on a category moves there.
  await page.getByRole("button", { name: "Wiring" }).click();
  await page.locator('[data-page-row="mains-connection"]').dragTo(page.locator('[data-category-row="later"]'));
  await expect(page.getByText("Page moved to “Later”")).toBeVisible();
  await expect(page.locator('[data-page-row="mains-connection"]')).toHaveCount(0);
  await page.getByRole("button", { name: "Later" }).click();
  await expect(page.locator('[data-page-row="mains-connection"]')).toHaveCount(1);
});

test("on a phone the admin lists pages and opens the editor without sideways scrolling", async ({ page }) => {
  await signIn(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/admin/content/handbook/getting-started");
  // The tree steps aside for the category's pages; the path leads back.
  await expect(page.getByRole("heading", { name: "Projects" })).toBeHidden();
  await page.getByText("Setting up the widget").first().click();
  await expect(page.getByRole("textbox", { name: "Title" })).toBeVisible();
  const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  expect(scroll).toBeLessThanOrEqual(inner);
  await page.getByRole("navigation", { name: "Path" }).getByRole("button", { name: "Handbook" }).click();
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
});

test("Ctrl+K finds a page by its title and opens an area by its name", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  await page.keyboard.press("Control+k");
  const palette = page.getByRole("dialog", { name: "Search or jump to" });
  await palette.getByRole("combobox").fill("setting up");
  await expect(palette.getByRole("option", { name: /Setting up the widget/ })).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(palette).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("Setting up the widget");

  // Looking at a page, in both editors, is not a change to it.
  await expect(page.getByRole("textbox", { name: "Page text" }).or(page.locator("textarea.editor-text"))).toBeVisible();
  await page.getByRole("button", { name: "Visual" }).click();
  await expect(page.getByRole("textbox", { name: "Page text" })).toBeVisible();
  await page.getByRole("button", { name: "Markdown" }).click();
  await expect(page.locator("textarea.editor-text")).toBeVisible();
  await expect(page.getByText(/^Unsaved/)).toHaveCount(0);

  await page.getByRole("button", { name: "Search or jump" }).click();
  await palette.getByRole("combobox").fill("diagn");
  await palette.getByRole("option", { name: /Diagnostics/ }).click();
  await expect(page).toHaveURL(/\/admin\/diagnostics$/);
  expect(errors).toEqual([]);
});

test("a new page from anywhere: title, place, text, published in one click", async ({ page, request }) => {
  const errors = watchErrors(page);
  await signIn(page);
  // From the overview, with nothing picked in the content tree.
  await page.goto("/admin");
  await page.locator("main").getByRole("button", { name: "New page" }).click();
  const dialog = page.getByRole("dialog", { name: "New page" });
  await dialog.getByLabel("Page title").fill("Spare parts");
  await dialog.getByLabel("Project").selectOption({ label: "Handbook" });
  await dialog.getByLabel("Category").selectOption({ label: "Create a new category…" });
  await dialog.getByLabel("Name of the new category").fill("Service");
  await dialog.getByRole("button", { name: "Continue to the text" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("Spare parts");
  await page.getByRole("button", { name: "Markdown" }).click();
  await page.locator("textarea").first().fill("Order them by number.\n");
  await page.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: /^Saved / })).toBeVisible();
  // Live now, so the button that makes it live is gone.
  await expect(page.getByRole("button", { name: "Publish", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Published" })).toBeVisible();
  await expect
    .poll(async () => (await request.get("/api/public/projects/handbook/pages/spare-parts")).status())
    .toBe(200);
  // ...and the switch takes it back in the same sitting.
  await page.getByRole("button", { name: "Published" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect
    .poll(async () => (await request.get("/api/public/projects/handbook/pages/spare-parts", { maxRedirects: 0 })).status())
    .toBe(404);
  expect(errors).toEqual([]);
});


/** What axe finds that a reader or author would actually hit: WCAG A and
 *  AA rules, serious and critical only. */
async function accessibilityProblems(page: Page): Promise<string[]> {
  // The site's branding (accent, header style) arrives a moment after the
  // page itself; measured halfway, a header can be one scheme's colour with
  // the other's label.
  await page.waitForLoadState("networkidle");
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return result.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")

    .map((v) => `${page.url()} ${v.id}: ${v.nodes.slice(0, 3).map((n) => `${n.target.join(" ")} ${JSON.stringify(n.any[0]?.data ?? "")}`).join(" | ")}`);
}

test("public pages and the admin pass an accessibility check, light and dark", async ({ page }) => {
  const problems: string[] = [];
  for (const scheme of ["light", "dark"] as const) {
    // Reduced motion: axe measures colours, and a page still fading in
    // (the view transitions) would read as low contrast.
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
    for (const path of ["/", "/p/handbook", "/p/handbook/pages/mains-connection", "/search?q=widget"]) {
      await page.goto(path);
      await expect(page.locator("h1").first()).toBeVisible();
      problems.push(...(await accessibilityProblems(page)));
    }
  }
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await signIn(page);
  problems.push(...(await accessibilityProblems(page)));
  const nav = page.getByRole("navigation", { name: "Admin" });
  for (const name of ["Projects and pages", "Approvals", "Insights", "Quality", "Settings", "Branding", "Accounts", "Diagnostics"]) {
    if (SETTINGS.includes(name)) await openSettings(page, name);
    else await nav.getByRole("link", { name, exact: true }).click();
    await page.waitForLoadState("networkidle");
    problems.push(...(await accessibilityProblems(page)));
  }
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("dialog", { name: "Search or jump to" })).toBeVisible();
  problems.push(...(await accessibilityProblems(page)));
  await page.keyboard.press("Escape");
  // The editor, visual mode.
  await nav.getByRole("link", { name: "Projects and pages", exact: true }).click();
  await page.getByText("Handbook", { exact: true }).click();
  await page.getByRole("button", { name: "Getting started" }).click();
  await page.getByText("Setting up the widget").first().click();
  await page.getByRole("button", { name: "Visual" }).click();
  await expect(page.getByRole("textbox", { name: "Page text" })).toBeVisible();
  problems.push(...(await accessibilityProblems(page)));
  expect(problems).toEqual([]);
});

test("page properties and redirects are saved and take effect", async ({ page }) => {
  await signIn(page);
  await page.goto("/admin/content/handbook/getting-started");
  await page.getByText("Setting up the widget").first().click();
  const properties = page.getByRole("button", { name: "Properties", exact: true });
  await properties.click();
  await page.getByLabel(/^Description for search engines/).fill("How to set up a widget.");
  await page.getByLabel("Further addresses").fill("Widget Setup");
  await page.getByRole("button", { name: "Save properties" }).click();
  await expect(page.getByText("Properties saved.")).toBeVisible();
  // Shown as stored: the name became an address.
  await expect(page.getByLabel("Further addresses")).toHaveValue("widget-setup");

  const alias = await page.request.get("/p/handbook/pages/widget-setup");
  expect(alias.url()).not.toContain("widget-setup");
  expect(await alias.text()).toContain('content="How to set up a widget."');

  await page.goto("/admin/import");
  await page.getByLabel("Redirects from old addresses").fill("/old/widget.html /p/handbook/pages/widget-setup");
  await page.getByRole("button", { name: "Save redirects" }).click();
  await expect(page.getByText("Redirects saved.")).toBeVisible();
  await page.goto("/old/widget.html");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Setting up the widget");
});

test("building blocks work for readers and pass the accessibility check", async ({ page }) => {
  await signIn(page);
  const headers = { Origin: new URL(page.url()).origin };
  const { projects } = await (await page.request.get("/api/admin/projects")).json();
  const handbook = projects.find((p: { slug: string }) => p.slug === "handbook");
  const { categories } = await (await page.request.get(`/api/admin/projects/${handbook.id}/categories`)).json();
  const category = categories.find((c: { slug: string }) => c.slug === "getting-started");
  const made = await page.request.post("/api/admin/pages", {
    headers,
    data: {
      category_id: category.id,
      title: "Building blocks",
      markdown_content: [
        "<!-- faq -->", "#### Can I go back?", "Yes, at any time.", "#### Is it free?", "It is.", "<!-- /faq -->",
        "<!-- checklist -->", "- [ ] Make a backup\n- [ ] Install the update",
        "<!-- stats -->", "- **24 h** Response time\n- **0** Cookies",
        "<!-- video -->", "[How to install it](https://www.youtube.com/watch?v=abcdefghijk)",
        "```csv table title=\"Sizes\"\nName;Price\nSmall;4,50\n```",
        "```chart bar title=\"Visits\"\nMonth,2025,2026\nMay,1,2\nJune,3,4\n```",
        "Press `kbd:Ctrl+K`.",
      ].join("\n\n"),
    },
  });
  expect(made.ok(), await made.text()).toBe(true);
  const published = await page.request.post(`/api/admin/pages/${(await made.json()).id}/publish?published=true`, { headers });
  expect(published.ok(), await published.text()).toBe(true);
  const address = "/p/handbook/pages/building-blocks";

  // Nothing may be asked of the video site before somebody presses play.
  const elsewhere: string[] = [];
  page.on("request", (r) => { if (!r.url().includes("127.0.0.1") && r.url().startsWith("http")) elsewhere.push(r.url()); });

  // A question's address opens its answer, and only that one.
  await page.goto(`${address}#q-is-it-free`);
  await expect(page.getByText("It is.", { exact: true })).toBeVisible();
  await expect(page.getByText("Yes, at any time.")).toBeHidden();

  // A tick is still there after coming back.
  const box = page.getByRole("checkbox", { name: "Make a backup" });
  await box.check();
  await page.reload();
  await expect(box).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Install the update" })).not.toBeChecked();

  await expect(page.getByRole("img", { name: "Visits" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Sizes" })).toBeVisible();
  expect(elsewhere).toEqual([]);

  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
    await page.goto(address);
    await expect(page.getByRole("img", { name: "Visits" })).toBeVisible();
    expect(await accessibilityProblems(page)).toEqual([]);
  }
});

test("the search is taught in the admin and used by readers", async ({ page }) => {
  await signIn(page);
  const errors = watchErrors(page);
  // A tag, through the page's properties.
  await page.goto("/admin/content/handbook/getting-started");
  await page.getByText("Setting up the widget").first().click();
  await page.getByRole("button", { name: "Properties", exact: true }).click();
  await page.getByLabel("Tags", { exact: true }).fill("Hardware, hardware");
  await page.getByRole("button", { name: "Save properties" }).click();
  await expect(page.getByText("Properties saved.")).toBeVisible();
  await expect(page.getByLabel("Tags", { exact: true })).toHaveValue("Hardware");

  // A synonym and a pinned page.
  await page.goto("/admin/search-settings");
  await page.getByLabel(/^Same meaning/).fill("widget, contraption");
  await page.getByLabel(/^Pinned pages/).fill("first steps = /p/handbook/pages/building-blocks");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Search settings saved.")).toBeVisible();

  await page.goto("/search?q=contraption");
  await expect(page.getByRole("link", { name: /Setting up the widget/ })).toBeVisible();
  await page.goto("/search?q=first+steps");
  await expect(page.locator("main a", { hasText: "Building blocks" }).first()).toContainText("Recommended page");

  await page.goto("/a-z");
  await expect(page.getByRole("heading", { name: "S", exact: true })).toBeVisible();
  await page.goto("/tags");
  await page.getByRole("link", { name: /^Hardware/ }).click();
  await page.getByRole("link", { name: /Setting up the widget/ }).click();
  await expect(page.getByRole("list", { name: "Tags" }).getByRole("link", { name: "Hardware" })).toBeVisible();
  expect(errors).toEqual([]);

  const problems: string[] = [];
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const path of ["/a-z", "/tags", "/search?q=contraption", "/admin/search-settings"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    problems.push(...(await accessibilityProblems(page)));
  }
  expect(problems).toEqual([]);
});

test("a long page is comfortable to read: own values, tables, passages, ticks, versions", async ({ page }) => {
  await signIn(page);
  const errors = watchErrors(page);
  const headers = { Origin: new URL(page.url()).origin };
  const send = async (method: "post" | "put", url: string, data: object = {}) => {
    const answer = await page.request[method](url, { headers, data });
    expect(answer.ok(), await answer.text()).toBe(true);
    return answer.json();
  };
  const filler = (name: string) => [`## ${name}`, ...Array.from({ length: 14 }, (_, i) => `Paragraph ${i + 1} about ${name.toLowerCase()}, long enough to fill a line or two of the page on any screen.`)];
  const text = (port: string) =>
    [
      "Read this carefully before the first start.",
      "<!-- values -->", "- **Your domain**: `docs.example.com`",
      "```bash\ncurl https://docs.example.com/health --header 'Accept: application/json' --header 'X-Request-Source: documentation-example' --retry 5\n```",
      `The service listens on port ${port}.`,
      ["| Name | Size |", "|---|---|", ...["10 MB", "9 MB", "120 MB", "33 MB", "1 MB", "2 MB", "3 MB", "4 MB", "5 MB", "6 MB"].map((size, i) => `| Part ${i + 1} | ${size} |`)].join("\n"),
      ...filler("Preparing"), ...filler("Installing"), ...filler("Checking"),
      "See [the project](https://example.com/project).",
    ].join("\n\n");
  const project = await send("post", "/api/admin/projects", { name: "Reading" });
  const category = await send("post", `/api/admin/projects/${project.id}/categories`, { name: "Guide" });
  const made = await send("post", "/api/admin/pages", { category_id: category.id, title: "Long page", markdown_content: text("8000") });
  await send("post", `/api/admin/pages/${made.id}/publish?published=true`);
  const address = "/p/reading/pages/long-page";
  await page.goto(address);

  // An own value in the examples, still there after a reload.
  const code = page.locator(".code-block pre").first();
  await page.getByLabel("Your domain").pressSequentially("wiki.test");
  await expect(code).toContainText("https://wiki.test/health");
  await page.reload();
  await expect(code).toContainText("https://wiki.test/health");

  // Long lines wrap on request.
  await code.hover();
  await page.getByRole("button", { name: "Wrap long lines of code" }).click();
  expect(await code.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);

  // Sizes sort as numbers, and a filter narrows them down.
  const firstCell = page.locator(".markdown-body tbody tr").first();
  await page.getByRole("button", { name: "Size" }).click();
  await expect(firstCell).toContainText("1 MB");
  await page.getByRole("button", { name: "Size" }).click();
  await expect(firstCell).toContainText("120 MB");
  await page.getByLabel("Filter the table").fill("33");
  await expect(page.locator(".markdown-body tbody tr")).toHaveCount(1);

  // Only the text, and back.
  await page.getByRole("heading", { name: "Long page" }).click();
  await page.keyboard.press("f");
  await expect(page.locator(".site-header")).toBeHidden();
  await page.keyboard.press("Escape");
  await expect(page.locator(".site-header")).toBeVisible();

  // A link to a passage marks and shows it.
  await page.goto(`${address}#text=Paragraph%207%20about%20installing`);
  await expect(page.getByText("Paragraph 7 about installing")).toBeInViewport();
  expect(await page.evaluate(() => [...(CSS.highlights.get("passage") ?? [])].map(String))).toEqual(["Paragraph 7 about installing"]);

  // Going on where the reading stopped, on the next visit.
  await page.goto(address);
  await page.locator("#installing").scrollIntoViewIfNeeded();
  await page.evaluate(() => document.getElementById("installing")!.scrollIntoView());
  await page.waitForTimeout(700);
  await page.goto("/");
  await page.goto(address);
  await page.getByRole("button", { name: "Go on at “Installing”" }).click();
  await expect(page.locator("#installing")).toBeInViewport();

  await page.getByRole("button", { name: "Tick off as read" }).click();
  await expect(page.getByText("1 of 1 read")).toBeVisible();

  // The menu: a code for the phone.
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.getByRole("button", { name: "More for this page" }).click();
  await page.getByRole("button", { name: "Go on reading on your phone" }).click();
  await expect(page.getByRole("dialog").getByRole("img", { name: /long-page$/ })).toBeVisible();
  await page.keyboard.press("Escape");

  // What changed since a frozen version.
  await send("post", "/api/admin/projects/reading/versions", { id: "v1.0", label: "1.0" });
  const { projects } = await (await page.request.get("/api/admin/projects")).json();
  const id = projects.find((p: { slug: string }) => p.slug === "reading").id;
  const { categories } = await (await page.request.get(`/api/admin/projects/${id}/categories`)).json();
  const { pages } = await (await page.request.get(`/api/admin/categories/${categories[0].id}/pages`)).json();
  await send("put", `/api/admin/pages/${pages[0].id}`, { title: "Long page", markdown_content: text("9000"), category_id: categories[0].id });
  await page.goto(address);
  await page.getByRole("button", { name: "More for this page" }).click();
  await page.getByRole("link", { name: "Compare with another version" }).click();
  await expect(page.locator(".version-change del")).toHaveText("8000");
  await expect(page.locator(".version-change ins")).toHaveText("9000");
  expect(errors).toEqual([]);

  const problems: string[] = [];
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
    await page.evaluate(() => localStorage.setItem("docuwaves-reader", "{}"));
    for (const path of [address, `${address}?compare=v1.0`]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      problems.push(...(await accessibilityProblems(page)));
    }
  }
  await page.getByRole("button", { name: "Text display" }).click();
  await page.getByText("High contrast").click();
  problems.push(...(await accessibilityProblems(page)));
  expect(problems).toEqual([]);
});

test("the quality report leads to the place and fixes a link; renames and deletions keep links in mind", async ({ page }) => {
  await signIn(page);
  const send = async (method: "post" | "put", path: string, data: object) => {
    const answer = await page.request[method](path, { data, headers: { Origin: new URL(page.url()).origin } });
    expect(answer.ok(), `${path}: ${await answer.text()}`).toBe(true);
    return answer.json();
  };
  await send("post", "/api/admin/projects", { name: "Unchecked" });
  const project = await send("post", "/api/admin/projects", { name: "Checked" });
  const category = await send("post", `/api/admin/projects/${project.id}/categories`, { name: "Guide" });
  const words = "These are enough words for a page that is neither empty nor long, so nothing is said about it.";
  const create = async (title: string, markdown_content: string) => {
    const made = await send("post", "/api/admin/pages", { title, markdown_content, category_id: category.id });
    await send("post", `/api/admin/pages/${made.id}/publish?published=true`, {});
    return made;
  };
  await create("Restore", `${words}\n\n## Steps\n\nThen utilise it.`);
  await create("Start", `${words}\n\nGo to [restoring](/p/checked/pages/restor).`);

  await page.goto("/admin/quality");
  await page.getByRole("combobox", { name: "Project" }).selectOption("checked");
  await expect(page.getByText("Pages: 2 · Errors: 1 · Warnings: 0")).toBeVisible();
  await expect(page.getByText("line 3: /p/checked/pages/restor")).toBeVisible();
  const problems = await accessibilityProblems(page);
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByText("Pages: 2 · Errors: 0 · Warnings: 0")).toBeVisible();

  // A word the team wants to avoid.
  await page.getByText("Your own writing rules").click();
  await page.getByRole("textbox", { name: "Your own writing rules" }).fill("utilise = use");
  await page.getByRole("button", { name: "Save the rules" }).click();
  await page.locator("summary", { hasText: /^Warning:\s*Writing rules/ }).click();
  await expect(page.getByText("Suggestion: use")).toBeVisible();
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  problems.push(...(await accessibilityProblems(page)));
  expect(problems).toEqual([]);

  // Straight to the page; a rename takes the link along, a key is noticed.
  await page.getByRole("button", { name: "Restore", exact: true }).click();
  await expect(page).toHaveURL(/page=restore/);
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("Restore");
  await page.getByRole("textbox", { name: "Title" }).fill("Bring back");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Links on other pages now use the new address. Pages changed: 1.")).toBeVisible();

  // Deleting a page others link to names them first.
  await page.goto("/admin/content/checked/guide");
  const row = page.locator("div.group").filter({ hasText: "Bring back" });
  await row.hover();
  await row.getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("Still linking to it: „Start“.")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(row).toHaveCount(1);
});

test("a large photo is scaled down before it is uploaded", async ({ page }) => {
  await openPageInEditor(page, "Setting up the widget");
  const photo = await page.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 4000;
    c.height = 3000;
    const ctx = c.getContext("2d")!;
    for (let i = 0; i < 400; i++) {
      ctx.fillStyle = `hsl(${i * 7} 80% 50%)`;
      ctx.fillRect((i % 20) * 200, Math.floor(i / 20) * 150, 200, 150);
    }
    return c.toDataURL("image/jpeg", 0.95);
  });
  await page.getByRole("button", { name: "Insert image" }).click();
  await page.locator('input[type="file"][accept*=".png"]').setInputFiles({
    name: "holiday.jpg",
    mimeType: "image/jpeg",
    buffer: Buffer.from(photo.split(",")[1], "base64"),
  });
  const shown = page.getByTitle("holiday.jpg");
  await expect(shown).toBeVisible();
  const size = await page.evaluate(async () => {
    const image = document.querySelector<HTMLImageElement>('img[src*="holiday"]')!;
    await image.decode();
    return [image.naturalWidth, image.naturalHeight];
  });
  expect(size).toEqual([2560, 1920]);
});

test("a page is copied, made a template, moved to another project and brought back from the trash", async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  const ids = await page.evaluate(async () => {
    const call = async (path: string, body?: object) => {
      const r = await fetch(`/api/admin${path}`, {
        method: body ? "POST" : "GET",
        headers: { "Content-Type": "application/json" },
        body: body && JSON.stringify(body),
      });
      if (!r.ok) throw new Error(`${path}: ${r.status}`);
      return r.json();
    };
    const add = async (name: string) => {
      const project = await call("/projects", { name });
      return (await call(`/projects/${project.id}/categories`, { name: "Start" })).id;
    };
    const [from, to] = [await add("Moving out"), await add("Moving in")];
    const first = await call("/pages", { title: "Traveller", category_id: from, markdown_content: "Some text here." });
    await fetch(`/api/admin/pages/${first.id}/publish?published=true`, { method: "POST" });
    return { from, to };
  });
  expect(ids.from).toBeTruthy();

  await page.goto("/admin/content/moving-out/start");
  const row = page.locator('[data-page-row="traveller"]');
  const menu = async (action: string) => {
    await row.hover();
    await row.getByRole("button", { name: "More actions" }).click();
    await row.getByRole("button", { name: action }).click();
  };
  await menu("Save as template");
  await page.getByLabel("Name of the template").fill("Trip report");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText('Saved the template "Trip report"')).toBeVisible();

  await menu("Duplicate");
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toHaveValue("Traveller (copy)");

  // A note for the others, and what was changed.
  await page.getByRole("button", { name: "Internal notes" }).click();
  const note = page.getByRole("textbox", { name: "New note" });
  await note.fill("Ask @ad");
  await page.getByRole("button", { name: "@admin" }).click();
  await expect(note).toHaveValue("Ask @admin ");
  await page.getByRole("button", { name: "Save note" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: "Ask @admin" })).toBeVisible();
  await title.fill("Second Traveller");
  await page.getByLabel("What did you change?").fill("Its own name");
  await page.getByRole("button", { name: "Save", exact: true }).first().click();
  await expect(page.getByText("Saved this minute")).toBeVisible();
  await expect(page.getByText("Ask @admin")).toBeVisible();
  await page.getByRole("button", { name: "History", exact: true }).click();
  await page.getByRole("button", { name: /Second Traveller: Its own name/ }).click();
  await expect(page.locator(".diff-line mark").first()).toBeVisible();
  await expect(page.getByLabel("Compare with")).toBeVisible();

  await page.goto("/admin/content/moving-out/start");
  await menu("To another project");
  await page.getByRole("combobox", { name: "Project" }).selectOption({ label: "Moving in" });
  await expect(page.getByRole("combobox", { name: "Category" })).toHaveValue(String(ids.to));
  await page.getByRole("button", { name: "Move", exact: true }).click();
  await expect(page.getByText('"Traveller" has moved.')).toBeVisible();
  await expect(row).toHaveCount(0);
  await page.goto("/p/moving-out/pages/traveller");
  await expect(page).toHaveURL(/\/p\/moving-in\/pages\/traveller$/);
  await expect(page.getByText("Some text here.")).toBeVisible();

  await page.goto("/admin/content/moving-in/start");
  await row.hover();
  // Sent only once "Undo" is no longer offered.
  const deleted = page.waitForResponse((r) => r.request().method() === "DELETE", { timeout: 15_000 });
  await row.getByRole("button", { name: "Delete" }).click();
  await deleted;
  await openSettings(page, "Trash");
  await expect(page.getByRole("listitem").filter({ hasText: "deleted this minute by admin" })).toBeVisible();
  const problems = await accessibilityProblems(page);
  await page.getByRole("button", { name: 'Bring back "Traveller"' }).click();
  await expect(title).toHaveValue("Traveller");
  expect(problems).toEqual([]);
  expect(errors).toEqual([]);
});

test("formatted text is pasted as Markdown, and properties go to several pages", async ({ page }) => {
  await signIn(page);
  await page.goto("/admin/content/moving-out/start");
  await page.getByRole("button", { name: "New page" }).last().click();
  await page.getByRole("button", { name: "Trip report", exact: true }).click();
  await page.getByRole("button", { name: "Markdown", exact: true }).click();
  const text = page.locator("textarea").first();
  await expect(text).toHaveValue(/Some text here/);
  await text.fill("");
  await text.evaluate((field) => {
    const data = new DataTransfer();
    data.setData("text/html", "<h2>Plan</h2><ul><li>one</li><li><b>two</b></li></ul>");
    data.setData("text/plain", "Plan\none\ntwo");
    field.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
  });
  await expect(text).toHaveValue("## Plan\n\n- one\n- **two**");
  await page.getByRole("button", { name: "Text only" }).click();
  await expect(text).toHaveValue("Plan\none\ntwo");
  await page.getByRole("textbox", { name: "Title" }).fill("Pasted");
  await page.getByRole("button", { name: "Save", exact: true }).first().click();
  await expect(page.getByText("Saved this minute")).toBeVisible();

  await page.goto("/admin/content/moving-out/start");
  await page.getByLabel("Select all").check();
  await page.getByRole("button", { name: "Properties", exact: true }).click();
  await page.getByLabel("Add tags").fill("Trips");
  await page.getByLabel("Status").selectOption("beta");
  // The dialog closes at once; the pages are written when the answer comes.
  const written = page.waitForResponse((r) => r.url().includes("/pages/bulk") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Apply" }).click();
  expect((await written).ok()).toBe(true);
  const metas = await page.evaluate(async () => {
    const projects = (await (await fetch("/api/admin/projects")).json()).projects as { id: number; slug: string }[];
    const id = projects.find((p) => p.slug === "moving-out")!.id;
    const { categories } = await (await fetch(`/api/admin/projects/${id}/categories`)).json();
    const { pages } = await (await fetch(`/api/admin/categories/${categories[0].id}/pages`)).json();
    return pages.map((p: { meta: object }) => p.meta);
  });
  expect(metas).toEqual([{ tags: ["Trips"], status: "beta" }, { tags: ["Trips"], status: "beta" }]);
});

test("a private project opens with a password, and a page fits into another site", async ({ page, browser }) => {
  await signIn(page);
  await page.evaluate(async () => {
    const json = { "Content-Type": "application/json" };
    const post = async (path: string, body: object) =>
      (await fetch(`/api/admin${path}`, { method: "POST", headers: json, body: JSON.stringify(body) })).json();
    for (const [name, isPrivate] of [["For customers", true], ["Help pages", false]] as const) {
      const { id } = await post("/projects", { name, private: isPrivate, acknowledge_public_repo: true });
      const category = (await post(`/projects/${id}/categories`, { name: "Start" })).id;
      const page = await post("/pages", {
        category_id: category, title: "First steps", markdown_content: "## Begin\n\nPress the [button](https://example.org/).",
      });
      await fetch(`/api/admin/pages/${page.id}/publish?published=true`, { method: "POST" });
    }
  });
  await page.goto("/admin/content");
  await page.getByRole("button", { name: "For customers" }).hover();
  const row = page.locator("div.group").filter({ hasText: "For customers" });
  await row.getByRole("button", { name: "More", exact: true }).click();
  await row.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByLabel("Password for readers without an account").fill("only-for-you");
  await page.getByRole("button", { name: "Set", exact: true }).click();
  await expect(page.getByText("Password set.")).toBeVisible();

  const reader = await (await browser.newContext({ locale: "en-US" })).newPage();
  await reader.goto("/p/for-customers/pages/first-steps");
  await expect(reader.getByRole("heading", { name: "This documentation is protected" })).toBeVisible();
  expect(await accessibilityProblems(reader)).toEqual([]);
  await reader.getByLabel("Password").fill("wrong");
  await reader.getByRole("button", { name: "Open", exact: true }).click();
  await expect(reader.getByText("That password is not right.")).toBeVisible();
  await reader.getByLabel("Password").fill("only-for-you");
  await reader.getByRole("button", { name: "Open", exact: true }).click();
  await expect(reader.getByRole("heading", { level: 1, name: "First steps" })).toBeVisible();

  // A page of its own, and still without a header after following a link.
  await reader.goto("/p/help-pages/pages/first-steps?embed=1");
  await expect(reader.getByRole("heading", { name: "Begin" })).toBeVisible();
  await expect(reader.getByRole("banner")).toBeHidden();
  await reader.getByRole("link", { name: "Help pages" }).first().click();
  await expect(reader).toHaveURL(/\/p\/help-pages$/);
  await expect(reader.getByRole("banner")).toBeHidden();

  // The help window in somebody's application (any page will do as one).
  await reader.goto("/help.js");
  await reader.setContent(
    '<button data-docuwaves-help="first-steps">How?</button><script src="/help.js" data-project="help-pages"></script>',
  );
  await reader.getByRole("button", { name: "How?" }).click();
  const frame = reader.frameLocator("iframe");
  await expect(frame.getByRole("heading", { level: 1, name: "First steps" })).toBeVisible();
  await frame.getByRole("heading", { name: "Begin" }).click();
  await reader.keyboard.press("Escape");
  await expect(reader.getByRole("dialog")).toBeHidden();
  await expect(reader.getByRole("button", { name: "Help", exact: true })).toBeVisible();
  await reader.context().close();
});

test("maintenance mode, webhooks and signed-in devices", async ({ page, browser }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await signIn(page);
  await openSettings(page, "Diagnostics");
  await expect(page.getByRole("heading", { name: "What to do" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "What takes up the space" })).toBeVisible();
  await page.getByLabel("Note for everybody who edits").fill("Back at noon.");
  await page.getByRole("button", { name: "Switch on" }).click();
  await expect(page.getByText("Back at noon.")).toBeVisible();
  const refused = await page.evaluate(async () =>
    (await fetch("/api/admin/projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: '{"name":"X"}' })).status,
  );
  expect(refused).toBe(503);
  expect(await accessibilityProblems(page)).toEqual([]);
  await page.getByRole("button", { name: "End it" }).click();
  await expect(page.getByText("Back at noon.")).toHaveCount(0);

  await openSettings(page, "Webhooks");
  await expect(page.getByText("No address is set up yet.")).toBeVisible();

  const elsewhere = await (await browser.newContext({ locale: "en-US" })).newPage();
  await signIn(elsewhere);
  await openSettings(page, "Account");
  const devices = page.getByRole("listitem").filter({ hasText: "last active" });
  await expect(devices.first()).toBeVisible();
  await page.getByRole("button", { name: "Sign out all others" }).click();
  await expect(devices).toHaveCount(0);
  await elsewhere.goto("/admin");
  await expect(elsewhere.getByLabel("Password")).toBeVisible();
  await elsewhere.context().close();
  expect(errors).toEqual([]);
});
