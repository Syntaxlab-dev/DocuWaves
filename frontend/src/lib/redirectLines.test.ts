import { describe, expect, it } from "vitest";
import { fromLines, toLines } from "./redirectLines";

describe("redirects as lines", () => {
  it("reads pairs, however they are separated", () => {
    expect(fromLines("/a /b\n\n/c.html\t/d\n /e/* -> https://x.test/*  ")).toEqual({
      redirects: [
        { source: "/a", target: "/b" },
        { source: "/c.html", target: "/d" },
        { source: "/e/*", target: "https://x.test/*" },
      ],
      badLine: null,
    });
  });

  it("names the first line that is not a pair", () => {
    expect(fromLines("/a /b\n/only\n/x /y /z").badLine).toBe(2);
  });

  it("gives back what it wrote, spaces in an old address included", () => {
    expect(fromLines(toLines([{ source: "/my page", target: "/b" }])).redirects).toEqual([
      { source: "/my%20page", target: "/b" },
    ]);
  });
});
