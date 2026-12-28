import { describe, expect, it } from "vitest";
import type { IndexEntry } from "@/lib/api";
import { byLetter, letterOf, tagCounts } from "@/lib/pageIndex";

const page = (title: string, tags: string[] = []) => ({ title, tags }) as IndexEntry;

describe("the index", () => {
  it("files an umlaut under its letter and everything else under #", () => {
    expect(["Übersicht", "über", "„Zitat“", "2FA", "", "?"].map(letterOf)).toEqual(["U", "U", "Z", "#", "#", "#"]);
  });

  it("sorts letters, with # last", () => {
    const groups = byLetter([page("2FA"), page("Zoo"), page("Übersicht"), page("Update"), page("Apfel")], "de");
    expect(groups.map(([letter, pages]) => [letter, pages.map((p) => p.title)])).toEqual([
      ["A", ["Apfel"]],
      ["U", ["Übersicht", "Update"]],
      ["Z", ["Zoo"]],
      ["#", ["2FA"]],
    ]);
  });

  it("counts a tag once whatever its case", () => {
    expect(tagCounts([page("a", ["Setup", "Netz"]), page("b", ["setup"])], "de")).toEqual([["Netz", 1], ["Setup", 2]]);
  });
});
