import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import config from "../../tailwind.config";

/** Every .tsx file under src (not the tests). */
function componentFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === "tests" ? [] : componentFiles(full);
    return entry.name.endsWith(".tsx") ? [full] : [];
  });
}

function definedColours(): Set<string> {
  const names = new Set<string>();
  const colours = (config.theme?.extend?.colors ?? {}) as Record<string, string | Record<string, string>>;
  for (const [name, value] of Object.entries(colours)) {
    if (typeof value === "string") names.add(name);
    else for (const shade of Object.keys(value)) names.add(shade === "DEFAULT" ? name : `${name}-${shade}`);
  }
  return names;
}

describe("SVG paint classes", () => {
  // An unknown colour class makes Tailwind emit nothing, and an SVG shape with no fill is drawn
  // solid black. Nothing else fails, so this is checked here.
  it("refer only to colours the palette defines", () => {
    const known = definedColours();
    const keywords = new Set(["none", "current", "inherit", "transparent", "black", "white"]);
    const unknown: string[] = [];

    for (const file of componentFiles(path.resolve(__dirname, ".."))) {
      const source = readFileSync(file, "utf8");
      const pattern = /\b(?:fill|stroke)-([a-z]+(?:-[a-z]+)*)(?:\/\d+)?/g;
      let match: RegExpExecArray | null;
      while ((match = pattern.exec(source)) !== null) {
        const name = match[1];
        if (!known.has(name) && !keywords.has(name)) unknown.push(`${path.basename(file)}: ${match[0]}`);
      }
    }

    expect(unknown).toEqual([]);
  });
});
