import { expect, it } from "vitest";
import { addGlossaryCsv } from "./glossaryCsv";
import { unifiedDiff } from "./unifiedDiff";

it("adds terms and leaves the known ones alone", () => {
  const glossary = "SLA: Von Hand\nDeployment:\n  de: Ausliefern";
  const { text, added, known } = addGlossaryCsv(
    glossary,
    '\uFEFFBegriff;Bedeutung\nsla;Alt\nDeployment;Alt\nVPN;Ein Netz\n"C#";"Sprache: ""neu"""\nyes;Ja\nLeer;\n',
  );
  expect(text).toBe(`${glossary}\nVPN: Ein Netz\n"C#": "Sprache: \\"neu\\""\n"yes": Ja\n`);
  expect([added, known]).toEqual([3, 2]);
});

it("does not add the same file twice", () => {
  const once = addGlossaryCsv("", 'A,"x: y"\n"B: C",z').text;
  expect(addGlossaryCsv(once, 'A,"x: y"\n"B: C",z')).toEqual({ text: once, added: 0, known: 2 });
});

it("shows changes with a little of what is around them", () => {
  const lines = Array.from({ length: 20 }, (_, i) => `Zeile ${i}`);
  const after = lines.map((l, i) => (i === 10 ? "Neu" : l));
  expect(unifiedDiff(lines.join("\n"), after.join("\n"))).toBe(
    "@@\n Zeile 7\n Zeile 8\n Zeile 9\n-Zeile 10\n+Neu\n Zeile 11\n Zeile 12\n Zeile 13",
  );
  expect(unifiedDiff("a", "a")).toBe("");
});
