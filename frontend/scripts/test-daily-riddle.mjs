import assert from "node:assert/strict";
import { test } from "node:test";

const { parseRiddleMemory } = await import("../src/behaviors/daily-riddle.ts");
const kept = { day: "2026-12-25", tried: "10_12.5" };

test("the guesses of a day survive a round trip", () => {
  assert.deepEqual(parseRiddleMemory(JSON.stringify({ ...kept, more: 1 })), kept);
});

test("a damaged memory is ignored", () => {
  for (const bad of [
    null,
    "{",
    "null",
    JSON.stringify({ ...kept, tried: "" }),
    JSON.stringify({ ...kept, tried: "1_2_3_4_5_6" }),
    JSON.stringify({ ...kept, tried: "1&x=2" }),
    JSON.stringify({ ...kept, day: "today" }),
  ])
    assert.equal(parseRiddleMemory(bad), null);
});
