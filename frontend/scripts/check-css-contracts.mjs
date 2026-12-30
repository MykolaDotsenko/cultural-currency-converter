import { readdir, readFile } from "node:fs/promises";
import { extname, join, relative, resolve } from "node:path";

const STYLE_ROOT = resolve(process.cwd(), "src/styles");

async function collectCssFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];

  for (const entry of entries) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await collectCssFiles(path)));
    } else if (entry.isFile() && extname(entry.name) === ".css") {
      files.push(path);
    }
  }

  return files.sort();
}

const files = await collectCssFiles(STYLE_ROOT);
const defined = new Set();
const uses = [];

for (const file of files) {
  const css = await readFile(file, "utf8");

  for (const match of css.matchAll(/(--[a-z0-9-]+)\s*:/gi)) {
    defined.add(match[1]);
  }

  const lines = css.split("\n");
  lines.forEach((line, index) => {
    for (const match of line.matchAll(/var\(\s*(--[a-z0-9-]+)/gi)) {
      uses.push({
        name: match[1],
        file: relative(process.cwd(), file),
        line: index + 1,
      });
    }
  });
}

/**
 * One scale for the whole product. A size, a weight, a corner or a shadow of its own is how pages
 * drift apart, so a new one needs a token first. Sizes that follow a container or a parent, and
 * chart text, which is measured in the units of its drawing, stay free.
 */
const WEIGHTS = new Set(["400", "460", "600"]);
const FREE_SIZE = /var\(--text-|cqi|^[\d.]+em$|^inherit$|^1[0-9]px$|vh/;
const FREE_CORNER = /var\(--radius-|^0$|^50%$|^inherit$|^[23]px$|^0\.3rem$/;
const FREE_SHADOW = /^none$|var\(--(?:qa-)?shadow-|^inset |^0 0 0 /;
// Drawn objects, not interface: a coin of the wallet, the ring of the swap button, its focus.
const DRAWN_SHADOW = new Set([
  "0 0.4rem 0.9rem -0.4rem rgb(23 27 25 / 0.5)",
  "0 0.5rem 1.5rem rgb(23 27 25 / 0.06)",
  "0 0.125rem 0 var(--color-focus)",
]);
const offScale = [];

for (const file of files) {
  if (/(?:tokens|fonts)\.css$/.test(file)) continue;
  const css = (await readFile(file, "utf8")).replace(/\/\*[\s\S]*?\*\//g, (comment) =>
    comment.replace(/[^\n]/g, " "),
  );
  for (const match of css.matchAll(
    /(?<![\w-])(font|font-size|font-weight|border-radius|box-shadow):\s*([^;{}]+);/g,
  )) {
    const value = match[2].replace(/\s+/g, " ").trim();
    const fits = {
      font: () => value === "inherit" || WEIGHTS.has(value.split(" ")[0]),
      "font-size": () => FREE_SIZE.test(value),
      "font-weight": () => WEIGHTS.has(value) || value === "inherit",
      "border-radius": () => FREE_CORNER.test(value),
      "box-shadow": () => FREE_SHADOW.test(value) || DRAWN_SHADOW.has(value),
    }[match[1]];
    if (!fits()) {
      const line = css.slice(0, match.index).split("\n").length;
      offScale.push(`${match[1]}: ${value} at ${relative(process.cwd(), file)}:${line}`);
    }
  }
}

if (offScale.length > 0) {
  console.error("Styles outside the design scale (docs/03, ADR-061):");
  for (const item of offScale) console.error(`- ${item}`);
  process.exitCode = 1;
}

const unresolved = uses.filter(({ name }) => !defined.has(name));

if (unresolved.length > 0) {
  console.error("Undefined CSS custom properties detected:");
  for (const item of unresolved) {
    console.error(`- ${item.name} at ${item.file}:${item.line}`);
  }
  process.exitCode = 1;
} else {
  console.log(
    `CSS custom-property contract ok: ${defined.size} definitions, ${uses.length} uses across ${files.length} files.`,
  );
}
