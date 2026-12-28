import { describe, expect, it } from "vitest";
import { pinsFromLines, pinsToLines, settingsFromText, synonymsFromLines, synonymsToLines } from "@/lib/searchSettingsText";

describe("search settings as text", () => {
  it("reads back what it wrote", () => {
    const synonyms = [["Passwort", "Kennwort"], ["K8s", "Kubernetes"]];
    const pins = [{ query: "backup", pages: ["/p/a/pages/b", "/p/a/pages/c"] }];
    expect(synonymsFromLines(synonymsToLines(synonyms))).toEqual(synonyms);
    expect(pinsFromLines(pinsToLines(pins))).toEqual({ pins, badLine: null });
  });

  it("takes an address copied from the browser", () => {
    const { pins } = pinsFromLines("preise = https://docs.example.com/de/p/shop/pages/pricing?x=1#top");
    expect(pins[0].pages).toEqual(["/p/shop/pages/pricing"]);
  });

  it("names the first line that is not a pin, and skips blank ones", () => {
    expect(settingsFromText("", "\na = /p/a/pages/b\nnothing\n= /p/a/pages/b").badLine).toBe(3);
  });
});
