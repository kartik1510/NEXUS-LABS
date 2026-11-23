"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { authStatus, login, register, signInMessage } from "@/lib/auth";

type Mode = "sign-in" | "register";

export default function SignInPage() {
  const router = useRouter();
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [mode, setMode] = useState<Mode>("sign-in");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    authStatus().then(
      (status) => {
        if (!cancelled) setEnabled(status.enabled);
      },
      () => {
        if (!cancelled) setEnabled(false);
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setProblem(null);
    try {
      if (mode === "register") await register({ username, password });
      else await login({ username, password });
      router.push("/analyze");
    } catch (failure) {
      setProblem(signInMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  if (enabled === false) {
    return (
      <div className="max-w-prose py-16">
        <h1 className="m-0 font-document text-4xl">No accounts here</h1>
        <p className="mt-4 text-ink-soft">
          This app runs without accounts: every result stays on this machine and is deleted when it
          expires. Nothing to sign in to.
        </p>
      </div>
    );
  }

  return (
    <div className="max-w-md py-10 md:py-14">
      <h1 className="m-0 font-document text-4xl md:text-5xl">
        {mode === "register" ? "Create an account" : "Sign in"}
      </h1>
      <p className="mt-3 text-ink-soft">
        {mode === "register"
          ? "An account keeps your results and shows them again in your history."
          : "Sign in to see the results you made before."}
      </p>

      <form onSubmit={onSubmit} className="mt-8 grid gap-5" noValidate>
        <div>
          <label htmlFor="username" className="mb-1 block font-semibold">
            Username
          </label>
          <input
            id="username"
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
            className="w-full rounded-sm border border-rule bg-white px-3 py-2"
          />
        </div>
        <div>
          <label htmlFor="password" className="mb-1 block font-semibold">
            Password
          </label>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            className="w-full rounded-sm border border-rule bg-white px-3 py-2"
          />
        </div>

        {problem ? (
          <p role="alert" className="m-0 border-l-4 border-alert bg-alert-wash px-4 py-3 text-alert">
            {problem}
          </p>
        ) : null}

        <div>
          <button
            type="submit"
            disabled={busy || !username || !password}
            className="rounded-sm bg-ink px-6 py-3 font-semibold text-white disabled:opacity-60"
          >
            {busy ? "Working" : mode === "register" ? "Create an account" : "Sign in"}
          </button>
        </div>
      </form>

      <p className="mt-6 text-sm text-ink-soft">
        {mode === "register" ? (
          <>
            Already have an account?{" "}
            <button
              type="button"
              onClick={() => {
                setMode("sign-in");
                setProblem(null);
              }}
              className="font-semibold underline underline-offset-4"
            >
              Sign in
            </button>
          </>
        ) : (
          <>
            No account yet?{" "}
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setProblem(null);
              }}
              className="font-semibold underline underline-offset-4"
            >
              Create an account
            </button>
          </>
        )}
      </p>
    </div>
  );
}
