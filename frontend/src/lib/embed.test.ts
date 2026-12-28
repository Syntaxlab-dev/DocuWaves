import { describe, expect, it } from "vitest";
import { embedCode, embedMode } from "./embed";
import { deviceName } from "./device";
import { humanBytes } from "./bytes";

describe("embedding", () => {
  it("knows its two shapes and nothing else", () => {
    expect(["?embed=1", "?a=b&embed=help", "?embed=yes", ""].map(embedMode)).toEqual(["page", "help", "", ""]);
  });
  it("quotes the title for the attribute", () => {
    expect(embedCode("https://d.example/p/a/pages/b", 'The "A & B" <page>', 500)).toBe(
      '<iframe src="https://d.example/p/a/pages/b?embed=1" title="The &quot;A &amp; B&quot; &lt;page>" loading="lazy" style="width:100%;height:500px;border:0"></iframe>',
    );
  });
});

describe("deviceName", () => {
  it.each([
    ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36 Edg/130.0", "Edge, Windows"],
    ["Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15", "Safari, macOS"],
    ["Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/130.0 Mobile/15E148 Safari/604.1", "Chrome, iPhone"],
    ["Mozilla/5.0 (Android 15; Mobile; rv:132.0) Gecko/132.0 Firefox/132.0", "Firefox, Android"],
    ["curl/8.5.0", ""],
  ])("%s", (agent, name) => expect(deviceName(agent)).toBe(name));
});

it("says bytes in the unit a person would", () => {
  expect([0, 900, 1536, 5 * 1024 ** 3].map((n) => humanBytes(n, "en"))).toEqual(["0 B", "900 B", "1.5 KiB", "5 GiB"]);
});
