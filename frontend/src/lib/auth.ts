/**
 * Accounts: register, sign in, sign out, and who am I.
 *
 * The API only has these when the server runs with accounts switched on. The web app asks
 * ``GET /auth/status`` first, so it never shows an account button that would not work.
 */

import { type ApiRequestError, apiRequest } from "./api";
import { clearToken, getToken, setToken } from "./token";

export type Credentials = { username: string; password: string };
export type Session = { username: string; token: string };
export type AuthStatus = { enabled: boolean };

export function authStatus(): Promise<AuthStatus> {
  return apiRequest<AuthStatus>("/auth/status");
}

export async function register(credentials: Credentials): Promise<Session> {
  const session = await apiRequest<Session>("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(credentials),
  });
  setToken(session.token);
  return session;
}

export async function login(credentials: Credentials): Promise<Session> {
  const session = await apiRequest<Session>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(credentials),
  });
  setToken(session.token);
  return session;
}

export async function logout(): Promise<void> {
  try {
    await apiRequest<void>("/auth/logout", { method: "POST" });
  } finally {
    clearToken();
  }
}

export async function me(): Promise<{ username: string }> {
  return apiRequest<{ username: string }>("/auth/me");
}

export function isSignedIn(): boolean {
  return getToken() !== null;
}

/** The message to show when signing in fails. */
export function signInMessage(failure: unknown): string {
  const code = (failure as Partial<ApiRequestError> | null)?.code;
  if (code === "unauthorized") return "That username or password is not right.";
  if (code === "conflict") return "That username is already taken.";
  if (code === "invalid_request") return "Please check the username and the password.";
  if (code === "too_many_attempts") return "Too many attempts. Wait a few minutes and try again.";
  return "We could not sign you in. Please try again.";
}
