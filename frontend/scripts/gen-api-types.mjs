// Regenerates openapi.json (from the backend) and src/lib/api-types.ts (from openapi.json).
//   npm run gen:api           write both files
//   npm run check:api-types   regenerate into a temp dir and fail if the committed files differ
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const backend = join(root, "..", "backend");
const check = process.argv.includes("--check");

const targetDir = check ? mkdtempSync(join(tmpdir(), "skillbridge-api-")) : root;
const specPath = join(targetDir, "openapi.json");
const typesPath = check ? join(targetDir, "api-types.ts") : join(root, "src", "lib", "api-types.ts");

execFileSync("uv", ["run", "python", "-m", "scripts.export_openapi", specPath], {
  cwd: backend,
  stdio: "inherit",
});
execFileSync(join(root, "node_modules", ".bin", "openapi-typescript"), [specPath, "-o", typesPath], {
  stdio: "inherit",
});

if (check) {
  const pairs = [
    [specPath, join(root, "openapi.json")],
    [typesPath, join(root, "src", "lib", "api-types.ts")],
  ];
  const stale = pairs.filter(([fresh, committed]) => readFileSync(fresh, "utf8") !== readFileSync(committed, "utf8"));
  if (stale.length > 0) {
    console.error("API types are out of date with the backend. Run: npm run gen:api");
    process.exit(1);
  }
  console.log("API types are up to date.");
}
