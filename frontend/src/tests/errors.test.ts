import { describe, expect, it } from "vitest";

import { ERROR_CODES, friendlyMessage } from "@/lib/errors";

describe("friendlyMessage", () => {
  it("has plain-language text for every error code and for network failures", () => {
    for (const code of [...ERROR_CODES, "network_error"] as const) {
      const message = friendlyMessage(code);
      expect(message.length, code).toBeGreaterThan(15);
      expect(message, code).not.toMatch(/undefined|\[object|_/);
    }
  });

  it("covers exactly the nine domain codes plus the transport codes", () => {
    expect([...ERROR_CODES].sort()).toEqual(
      [
        "conflict",
        "corrupt_file",
        "expired",
        "file_too_large",
        "forbidden",
        "internal_error",
        "invalid_request",
        "model_unavailable",
        "no_text_layer",
        "not_found",
        "not_ready",
        "too_many_attempts",
        "too_many_pages",
        "unauthorized",
        "unknown_job",
        "unsupported_format",
      ].sort(),
    );
  });

  it("tells the user a scanned PDF needs a text version", () => {
    expect(friendlyMessage("no_text_layer")).toContain(
      "This PDF looks scanned; export a text version",
    );
  });

  it("states the limits the user can act on", () => {
    expect(friendlyMessage("file_too_large")).toContain("10 MB");
    expect(friendlyMessage("too_many_pages")).toContain("40");
  });

  it("falls back to a generic message for codes it does not know", () => {
    expect(friendlyMessage("something_new" as never)).toBe(friendlyMessage("internal_error"));
  });

  it("tells the user that a picture of a resume saved as a PDF has no text either", () => {
    const message = friendlyMessage("no_text_layer");

    expect(message).toContain("picture");
    expect(message).toContain("select the words");
  });
});
