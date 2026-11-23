import { describe, expect, it, vi } from "vitest";

import { authStatus, login, logout, me, register, signInMessage } from "@/lib/auth";
import { clearToken, getToken, setToken } from "@/lib/token";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const credentials = { username: "jane", password: "correct horse battery" };

describe("the auth client", () => {
  it("keeps the token after signing in", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ username: "jane", token: "secret-token" })),
    );

    await login(credentials);

    expect(getToken()).toBe("secret-token");
  });

  it("keeps the token after registering", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ username: "jane", token: "secret-token" })),
    );

    await register(credentials);

    expect(getToken()).toBe("secret-token");
  });

  it("forgets the token after signing out, even if the call fails", async () => {
    setToken("secret-token");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(logout()).rejects.toThrow();
    expect(getToken()).toBeNull();
  });

  it("sends the token when signing out", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    setToken("secret-token");

    await logout();

    const headers = new Headers((fetchMock.mock.calls[0] as [string, RequestInit])[1].headers);
    expect(headers.get("Authorization")).toBe("Bearer secret-token");
  });

  it("says whether this app has accounts", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ enabled: true })));

    await expect(authStatus()).resolves.toEqual({ enabled: true });
  });

  it("says who the signed-in user is", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ username: "jane" })));

    await expect(me()).resolves.toEqual({ username: "jane" });
  });

  it("does not keep a token when signing in fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ code: "unauthorized", message: "no" }, 401)),
    );
    clearToken();

    await expect(login(credentials)).rejects.toThrow();
    expect(getToken()).toBeNull();
  });
});

describe("signInMessage", () => {
  it("tells the person to wait after too many attempts, in plain words", () => {
    const message = signInMessage({ code: "too_many_attempts" });

    expect(message).toContain("Wait a few minutes");
    expect(message).not.toMatch(/too_many|429/);
  });

  it("still says the username or password is wrong for a plain refusal", () => {
    expect(signInMessage({ code: "unauthorized" })).toBe("That username or password is not right.");
  });
});
