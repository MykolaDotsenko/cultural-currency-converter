import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const source = join(dirname(fileURLToPath(import.meta.url)), "../src");
const files = readdirSync(source, { recursive: true, encoding: "utf8" })
  .filter((file) => file.endsWith(".ts") && !file.startsWith("messages"))
  .map((file) => join(source, file));
const code = readFileSync(join(source, "messages.uk.ts"), "utf8");
const { outputText } = ts.transpileModule(code, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext },
});
const { UKRAINIAN } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

/** Every English text given to t() and every plural pair given to tn(). */
function used() {
  const texts = new Set();
  const plurals = new Map();
  const read = (node) => {
    if (ts.isStringLiteralLike(node)) return [node.text];
    if (ts.isConditionalExpression(node)) return [...read(node.whenTrue), ...read(node.whenFalse)];
    throw new Error(`A message must be written out: ${node.getText()}`);
  };
  for (const file of files) {
    const tree = ts.createSourceFile(file, readFileSync(file, "utf8"), 99, true);
    const visit = (node) => {
      if (ts.isCallExpression(node) && node.expression.getText() === "t") {
        for (const text of read(node.arguments[0])) texts.add(text);
      }
      if (ts.isCallExpression(node) && node.expression.getText() === "tn") {
        plurals.set(read(node.arguments[2])[0], read(node.arguments[1])[0]);
      }
      ts.forEachChild(node, visit);
    };
    visit(tree);
  }
  return { texts, plurals };
}

const holes = (text) => [...text.matchAll(/\{\w+\}/g)].map(([hole]) => hole).sort();

test("every browser message has a Ukrainian text and no text is left over", () => {
  const { texts, plurals } = used();
  assert.ok(texts.size > 100);
  assert.deepEqual(Object.keys(UKRAINIAN).sort(), [...texts, ...plurals.keys()].sort());
});

test("Ukrainian texts keep their values, and counts have three forms", () => {
  const { texts, plurals } = used();
  for (const text of texts) {
    assert.equal(typeof UKRAINIAN[text], "string", text);
    assert.deepEqual(holes(UKRAINIAN[text]), holes(text), text);
  }
  for (const many of plurals.keys()) {
    assert.equal(UKRAINIAN[many].length, 3, many);
    for (const form of UKRAINIAN[many]) assert.deepEqual(holes(form), holes(many), many);
  }
});
