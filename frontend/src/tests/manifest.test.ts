import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const publicDir = path.join(process.cwd(), "public");
const manifest = JSON.parse(readFileSync(path.join(publicDir, "manifest.webmanifest"), "utf8"));

function pngSize(file: string): [number, number] {
  const data = readFileSync(file);
  // PNG signature (8 bytes) + IHDR length/type (8 bytes), then width and height as uint32 BE.
  expect(data.subarray(1, 4).toString("ascii")).toBe("PNG");
  return [data.readUInt32BE(16), data.readUInt32BE(20)];
}

describe("web app manifest (makes the site installable)", () => {
  it("declares a standalone app with a name, start URL and colours", () => {
    expect(manifest.name).toBe("SkillBridge AI");
    expect(manifest.short_name.length).toBeLessThanOrEqual(12);
    expect(manifest.start_url).toBe("/");
    expect(manifest.display).toBe("standalone");
    expect(manifest.theme_color).toMatch(/^#[0-9a-f]{6}$/i);
    expect(manifest.background_color).toMatch(/^#[0-9a-f]{6}$/i);
  });

  it("ships real 192px, 512px and maskable icons", () => {
    const icons = manifest.icons as { src: string; sizes: string; type: string; purpose?: string }[];
    const purposes = (size: string) => icons.filter((i) => i.sizes === size).map((i) => i.purpose ?? "any");

    expect(purposes("192x192")).toContain("any");
    expect(purposes("512x512")).toContain("any");
    expect(purposes("512x512")).toContain("maskable");
    for (const icon of icons) {
      const file = path.join(publicDir, icon.src.replace(/^\//, ""));
      expect(existsSync(file), icon.src).toBe(true);
      const [w, h] = icon.sizes.split("x").map(Number);
      expect(pngSize(file), icon.src).toEqual([w, h]);
      expect(icon.type).toBe("image/png");
    }
  });
});
