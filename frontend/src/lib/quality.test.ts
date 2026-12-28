import { describe, expect, it } from "vitest";
import { shrinkImage, shrunkSize } from "./shrinkImage";
import { rulesFromLines, rulesToLines } from "./writingRulesText";

describe("writing rules as text", () => {
  it("reads and writes the same list", () => {
    const text = "Login = Anmeldung\neinfach";
    const { rules, badLine } = rulesFromLines(`\n${text}\n`);
    expect(badLine).toBeNull();
    expect(rules).toEqual({ Login: "Anmeldung", einfach: "" });
    expect(rulesToLines(rules)).toBe(text);
  });

  it("names the first line that is no rule", () => {
    expect(rulesFromLines("a = b\n= c\nx = x").badLine).toBe(2);
    expect(rulesFromLines("x = x").badLine).toBe(1);
  });
});

describe("shrinking a picture before the upload", () => {
  it("keeps the proportions and leaves small ones alone", () => {
    expect(shrunkSize(5120, 2560)).toEqual({ width: 2560, height: 1280 });
    expect(shrunkSize(1000, 4096)).toEqual({ width: 625, height: 2560 });
    expect(shrunkSize(2560, 1440)).toBeNull();
  });

  it("hands back what it cannot shrink", async () => {
    const drawing = new File(["<svg/>"], "a.svg", { type: "image/svg+xml" });
    expect(await shrinkImage(drawing)).toBe(drawing);
  });
});
