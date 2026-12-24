import assert from "node:assert/strict";
import { test } from "node:test";

const { linkWithDay, parseStoredDay } = await import("../src/behaviors/usual-day.ts");

globalThis.window = { location: { origin: "https://example.test" } };
const older = { home: "FI:helsinki", coffee: 3, lunch: 1, rides: 0, groceries: 0 };
const day = { ...older, burger: 0, taxi: 0, museum: 1 };

test("a remembered day survives a round trip", () => {
  assert.deepEqual(parseStoredDay(JSON.stringify({ ...day, price: 4 })), day);
});

test("a day kept before burgers, taxis and museums existed has none of them", () => {
  assert.deepEqual(parseStoredDay(JSON.stringify(older)), {
    ...older,
    burger: 0,
    taxi: 0,
    museum: 0,
  });
});

test("anything that is not a day is ignored", () => {
  for (const raw of [
    null,
    "",
    "nonsense",
    "null",
    "[]",
    "x".repeat(500),
    JSON.stringify({ ...day, home: "<b>" }),
    JSON.stringify({ ...day, coffee: 10 }),
    JSON.stringify({ ...day, coffee: 1.5 }),
    JSON.stringify({ ...day, coffee: "3" }),
    JSON.stringify({ ...day, coffee: 0, lunch: 0, museum: 0 }),
  ]) {
    assert.equal(parseStoredDay(raw), null, String(raw).slice(0, 60));
  }
});

test("links carry the remembered counts and never replace a stated home", () => {
  const plain = new URL(linkWithDay("/my-day/?there=JP", day), "https://example.test");
  assert.equal(plain.searchParams.get("coffee"), "3");
  assert.equal(plain.searchParams.get("home"), "FI:helsinki");

  const stated = new URL(linkWithDay("/my-day/?home=DE&there=JP", day), "https://example.test");
  assert.equal(stated.searchParams.get("home"), "DE");

  const own = new URL(linkWithDay("/my-day/?there=FI", day), "https://example.test");
  assert.equal(own.searchParams.has("home"), false);
});
