import assert from "node:assert/strict";
import { test } from "node:test";

const { toneOf, wordOf } = await import("../src/behaviors/atlas-tones.ts");

const figures = {
  first: 1960,
  home: "FI",
  names: { FI: "Finland", PL: "Poland" },
  times: { PL: [0, 433, 52] },
};

test("half as far is as strong a tone as twice as far", () => {
  const tones = [undefined, 0, 100, 111, 112, 140, 200, 90, 89, 70, 50].map(toneOf);
  assert.deepEqual(tones, ["none", "none", "0", "0", "1", "2", "3", "0", "-1", "-2", "-3"]);
});

test("the word names the place, the year and how far", () => {
  assert.equal(wordOf(figures, "PL", 1961, "en"), "Poland, 1961: × 4.3");
  assert.equal(wordOf(figures, "PL", 1962, "uk"), "Poland, 1962: × 0,52");
  assert.equal(wordOf(figures, "PL", 1960, "en"), "Poland, 1960: —");
  assert.equal(wordOf(figures, "FI", 1961, "en"), "Finland");
  assert.equal(wordOf(figures, "", 1961, "en"), "");
});
