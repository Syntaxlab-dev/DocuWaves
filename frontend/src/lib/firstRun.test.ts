import { describe, expect, it } from "vitest";
import { setupCodeFromHash } from "@/lib/firstRun";

describe("setupCodeFromHash", () => {
  it("reads the code out of the installer's link", () => {
    expect(setupCodeFromHash("#setup=0123456789abcdef")).toBe("0123456789abcdef");
  });

  it("ignores any other fragment", () => {
    for (const hash of ["", "#setup=", "#section", "#setup=a b", "#x&setup=abc"]) expect(setupCodeFromHash(hash)).toBe("");
  });
});
