import { beforeEach, describe, expect, it } from "vitest";
import { chartData, ticks } from "@/lib/chart";
import { readTicks, writeTicks } from "@/lib/checklist";
import { parseCsv, parseNumber } from "@/lib/csv";
import { tabFromHash } from "@/lib/tabs";
import { commandsOf } from "@/lib/terminal";
import { videoEmbed } from "@/lib/videoEmbed";

describe("csv", () => {
  it("reads quotes, and fills short rows", () => {
    expect(parseCsv('a, b\n"x, ""y""",1\n\nz\n').rows).toEqual([["a", "b"], ['x, "y"', "1"], ["z", ""]]);
  });
  it("finds the delimiter in the first line", () => {
    expect(parseCsv("a;b\n1,5;2\n").rows[1]).toEqual(["1,5", "2"]);
    expect(parseCsv('"a,b"\tc\n').delimiter).toBe("\t");
  });
  it("reads numbers in both notations", () => {
    expect(["1.234,5", "12,5", "1.5", "95 %", "x", ""].map((v) => parseNumber(v, ";"))).toEqual([1234.5, 12.5, 1.5, 95, null, null]);
    expect(parseNumber("1,234", ",")).toBe(1234);
  });
});

describe("charts", () => {
  it("takes names from the first column and keeps gaps", () => {
    expect(chartData("m,a,b\nJan,1,\nFeb,2,3\n")).toMatchObject({
      labels: ["Jan", "Feb"],
      series: [{ name: "a", values: [1, 2] }, { name: "b", values: [null, 3] }],
    });
  });
  it("is null when there is nothing to draw, or too much", () => {
    for (const source of ["", "a\n1", "a,b", "a,b\nx,y", "a,b,c,d,e,f\n1,2,3,4,5,6"]) expect(chartData(source)).toBeNull();
  });
  it("has round steps that include zero", () => {
    expect(ticks([120, 180])).toEqual([0, 50, 100, 150, 200]);
    expect(ticks([-3, 0.5])).toEqual([-3, -2, -1, 0, 1]);
    expect(ticks([0])[0]).toBe(0);
    expect(ticks([0.3])).toEqual([0, 0.1, 0.2, 0.3]);
  });
});

describe("terminal", () => {
  it("copies the commands, not the answers", () => {
    expect(commandsOf("$ ls \\\n  -la\ntotal 4\n$ pwd\n/home\n# a comment\n")).toBe("ls \\\n  -la\npwd");
    expect(commandsOf("# apt update\nHit:1\n")).toBe("apt update");
    expect(commandsOf("just text\n")).toBe("just text\n");
  });
});

describe("video", () => {
  const src = (url: string) => videoEmbed(url, "docs.test")?.src ?? null;
  it("knows the usual addresses", () => {
    expect(src("https://youtu.be/dQw4w9WgXcQ?t=1m5s")).toBe("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?autoplay=1&rel=0&start=65");
    expect(src("https://www.youtube.com/watch?v=dQw4w9WgXcQ")).toContain("youtube-nocookie.com/embed/dQw4w9WgXcQ");
    expect(src("https://vimeo.com/123456/abcdef12")).toBe("https://player.vimeo.com/video/123456?autoplay=1&dnt=1&h=abcdef12");
    expect(src("https://tube.example/w/abcDEF123")).toBe("https://tube.example/videos/embed/abcDEF123?autoplay=1");
  });
  it("frames nothing else, least of all this site", () => {
    for (const url of ["javascript:alert(1)", "http://youtu.be/dQw4w9WgXcQ", "https://docs.test/w/abcDEF123", "https://x.test/page", "https://youtu.be/a%22b", ""])
      expect(src(url)).toBeNull();
  });
});

describe("checklist ticks", () => {
  beforeEach(() => localStorage.clear());
  it("are kept per page and survive broken storage", () => {
    writeTicks("/a", ["one"]);
    writeTicks("/b", ["two"]);
    expect([readTicks("/a"), readTicks("/b"), readTicks("/c")]).toEqual([["one"], ["two"], []]);
    writeTicks("/a", []);
    expect(readTicks("/a")).toEqual([]);
    localStorage.setItem("docuwaves.checklists", "{broken");
    expect(readTicks("/b")).toEqual([]);
  });
});

it("an address opens the tab it names", () => {
  expect(tabFromHash(["macOS", "Red Hat"], "#tab-red-hat")).toBe(1);
  expect(tabFromHash(["macOS"], "#macos")).toBe(-1);
});
