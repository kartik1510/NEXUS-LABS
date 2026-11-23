/**
 * Where the session token lives.
 *
 * It is kept in its own module so the API client and the account helpers can both use it
 * without importing each other.
 */

const TOKEN_KEY = "skillbridge:token";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    // Storage can be blocked (private mode); the app then simply works signed out.
    return null;
  }
}

export function setToken(token: string): void {
  try {
    localStorage.setItem(TOKEN_KEY, token);
  } catch {
    // Nothing to do: without storage the session lasts until the tab is closed.
  }
}

export function clearToken(): void {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Nothing to forget if storage is blocked.
  }
}
