import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import HistoryPage from "@/app/history/page";
import SignInPage from "@/app/sign-in/page";
import { AuthNav } from "@/components/AuthNav";
import { ApiRequestError, apiRequest, listAnalyses } from "@/lib/api";
import { authStatus, login, me, register } from "@/lib/auth";
import { clearToken, getToken, setToken } from "@/lib/token";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, listAnalyses: vi.fn() };
});

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

vi.mock("@/lib/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/auth")>();
  return {
    ...actual,
    authStatus: vi.fn(),
    register: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    me: vi.fn(),
  };
});

const summary = {
  id: "5b0d3c1e-2f6a-4c8e-9a41-0d7a1b6c2e11",
  job_id: "junior-backend-engineer",
  job_title: "Junior Backend Engineer",
  score: 85,
  potential_score: null,
  matcher_mode: "keyword" as const,
  created_at: "2026-11-23T12:00:00Z",
  expires_at: "2026-11-24T12:00:00Z",
};

beforeEach(() => {
  localStorage.clear();
  vi.mocked(listAnalyses).mockReset();
  vi.mocked(authStatus).mockReset().mockResolvedValue({ enabled: true });
  vi.mocked(register).mockReset();
  vi.mocked(login).mockReset();
  // Not signed in, unless a test says otherwise.
  vi.mocked(me).mockReset().mockRejectedValue(new Error("no session"));
});

describe("token storage", () => {
  it("round-trips a token", () => {
    setToken("abc123");

    expect(getToken()).toBe("abc123");
  });

  it("has no token to begin with", () => {
    expect(getToken()).toBeNull();
  });

  it("forgets the token when it is cleared", () => {
    setToken("abc123");

    clearToken();

    expect(getToken()).toBeNull();
  });
});

describe("the API client", () => {
  it("sends the token as a bearer header when there is one", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    setToken("secret-token");

    await apiRequest("/analyses");

    const headers = new Headers((fetchMock.mock.calls[0] as [string, RequestInit])[1].headers);
    expect(headers.get("Authorization")).toBe("Bearer secret-token");
  });

  it("sends no authorization header when there is no token", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/analyses");

    const headers = new Headers((fetchMock.mock.calls[0] as [string, RequestInit])[1].headers);
    expect(headers.get("Authorization")).toBeNull();
  });
});

describe("AuthNav", () => {
  it("shows nothing at all when accounts are off", async () => {
    vi.mocked(authStatus).mockResolvedValue({ enabled: false });

    const { container } = render(<AuthNav />);

    await waitFor(() => expect(authStatus).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("offers a way in when accounts are on", async () => {
    render(<AuthNav />);

    expect(await screen.findByRole("link", { name: /sign in/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /history/i })).toBeInTheDocument();
  });

  it("shows the signed-in user and a way out", async () => {
    vi.mocked(me).mockResolvedValue({ username: "jane" });
    render(<AuthNav />);

    expect(await screen.findByText("jane")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /sign out/i })).toBeInTheDocument();
  });
});

describe("the sign-in page", () => {
  it("says so when this app has no accounts", async () => {
    vi.mocked(authStatus).mockResolvedValue({ enabled: false });

    render(<SignInPage />);

    expect(await screen.findByText(/no accounts/i)).toBeInTheDocument();
  });

  it("signs in and goes on to the analyze page", async () => {
    const user = userEvent.setup();
    vi.mocked(login).mockResolvedValue({ username: "jane", token: "secret-token" });
    render(<SignInPage />);

    await user.type(await screen.findByLabelText(/username/i), "jane");
    await user.type(screen.getByLabelText(/password/i), "correct horse battery");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() =>
      expect(login).toHaveBeenCalledWith({
        username: "jane",
        password: "correct horse battery",
      }),
    );
    expect(push).toHaveBeenCalledWith("/analyze");
  });

  it("creates an account", async () => {
    const user = userEvent.setup();
    vi.mocked(register).mockResolvedValue({ username: "jane", token: "secret-token" });
    render(<SignInPage />);

    await user.click(await screen.findByRole("button", { name: /create an account/i }));
    await user.type(screen.getByLabelText(/username/i), "jane");
    await user.type(screen.getByLabelText(/password/i), "correct horse battery");
    await user.click(screen.getByRole("button", { name: /create an account/i }));

    await waitFor(() =>
      expect(register).toHaveBeenCalledWith({
        username: "jane",
        password: "correct horse battery",
      }),
    );
  });

  it("explains a wrong password", async () => {
    const user = userEvent.setup();
    vi.mocked(login).mockRejectedValue(new ApiRequestError("unauthorized", 401));
    render(<SignInPage />);

    await user.type(await screen.findByLabelText(/username/i), "jane");
    await user.type(screen.getByLabelText(/password/i), "wrong");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/username or password/i);
  });
});

describe("the history page", () => {
  it("lists the results, newest first", async () => {
    vi.mocked(listAnalyses).mockResolvedValue([summary]);
    render(<HistoryPage />);

    expect(await screen.findByText("Junior Backend Engineer")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /junior backend engineer/i })).toHaveAttribute(
      "href",
      `/results/${summary.id}`,
    );
  });

  it("says so when there is nothing yet", async () => {
    vi.mocked(listAnalyses).mockResolvedValue([]);
    render(<HistoryPage />);

    expect(await screen.findByText(/no results yet/i)).toBeInTheDocument();
  });

  it("explains that this app has no accounts", async () => {
    vi.mocked(authStatus).mockResolvedValue({ enabled: false });
    render(<HistoryPage />);

    expect(await screen.findByText(/no accounts/i)).toBeInTheDocument();
    expect(listAnalyses).not.toHaveBeenCalled();
  });
});
