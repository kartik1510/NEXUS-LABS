import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  analysisStorageKey,
  isAnalysisId,
  loadAnalysis,
  removeAnalysis,
  saveAnalysis,
} from "@/lib/storage";

import { sampleAnalysis } from "./fixtures";

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.restoreAllMocks());

describe("analysis storage (this browser tab only)", () => {
  it("round-trips an analysis by id", () => {
    saveAnalysis(sampleAnalysis);

    expect(loadAnalysis(sampleAnalysis.id)).toEqual(sampleAnalysis);
  });

  it("returns null for an analysis it never saw", () => {
    expect(loadAnalysis("11111111-1111-4111-8111-111111111111")).toBeNull();
  });

  it.each(["../etc/passwd", "not-a-uuid", "", "a".repeat(200)])(
    "never touches storage for the malformed id %j",
    (id) => {
      const getItem = vi.spyOn(Storage.prototype, "getItem");

      expect(loadAnalysis(id)).toBeNull();
      expect(getItem).not.toHaveBeenCalled();
    },
  );

  it("treats corrupt or wrongly shaped data as missing", () => {
    sessionStorage.setItem(analysisStorageKey(sampleAnalysis.id), "{not json");
    expect(loadAnalysis(sampleAnalysis.id)).toBeNull();

    sessionStorage.setItem(analysisStorageKey(sampleAnalysis.id), JSON.stringify({ id: "x" }));
    expect(loadAnalysis(sampleAnalysis.id)).toBeNull();

    sessionStorage.setItem(
      analysisStorageKey(sampleAnalysis.id),
      JSON.stringify({ ...sampleAnalysis, id: "11111111-1111-4111-8111-111111111111" }),
    );
    expect(loadAnalysis(sampleAnalysis.id)).toBeNull(); // stored under the wrong id
  });

  it("survives a browser that blocks storage", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });

    expect(() => saveAnalysis(sampleAnalysis)).not.toThrow();
    expect(loadAnalysis(sampleAnalysis.id)).toBeNull();
  });

  it("removes a saved analysis", () => {
    saveAnalysis(sampleAnalysis);

    removeAnalysis(sampleAnalysis.id);

    expect(loadAnalysis(sampleAnalysis.id)).toBeNull();
  });

  it("recognises only version-4 UUIDs as analysis ids", () => {
    expect(isAnalysisId(sampleAnalysis.id)).toBe(true);
    expect(isAnalysisId("6ba7b810-9dad-11d1-80b4-00c04fd430c8")).toBe(false);
    expect(isAnalysisId("../x")).toBe(false);
  });
});
