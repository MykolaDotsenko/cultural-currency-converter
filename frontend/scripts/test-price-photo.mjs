import assert from "node:assert/strict";
import { test } from "node:test";

const { fittedSize } = await import("../src/behaviors/price-photo.ts");

test("a large photo is fitted by its longer side and keeps its shape", () => {
  assert.deepEqual(fittedSize(4096, 3072), { width: 2048, height: 1536 });
  assert.deepEqual(fittedSize(3000, 6000), { width: 1024, height: 2048 });
});

test("a small photo is never enlarged", () => {
  assert.deepEqual(fittedSize(640, 480), { width: 640, height: 480 });
});
