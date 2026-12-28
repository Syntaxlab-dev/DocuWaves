import { defineConfig, devices } from "@playwright/test";

/**
 * The guided installation, from the installer's link to the first page. Not
 * part of `npm run e2e`: it needs `installer/install.sh --web` waiting on
 * this machine, which installs for real. .github/workflows/installer.yml
 * runs it, with the link in WIZARD_URL.
 */
export default defineConfig({
  testDir: "e2e",
  testMatch: "installer.e2e.ts",
  workers: 1,
  retries: 0,
  timeout: 180_000,
  reporter: "list",
  use: { ...devices["Desktop Chrome"], locale: "en-US", trace: "retain-on-failure" },
});
