"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { authStatus, logout, me } from "@/lib/auth";

/**
 * The account links. Nothing is shown when the server has accounts switched off, so the app
 * never offers a button that would not work.
 */
export function AuthNav() {
  const [enabled, setEnabled] = useState(false);
  const [username, setUsername] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    authStatus().then(
      (status) => {
        if (cancelled) return;
        setEnabled(status.enabled);
        if (!status.enabled) return;
        me().then(
          (user) => {
            if (!cancelled) setUsername(user.username);
          },
          () => {
            // Not signed in: that is a normal state, not an error.
          },
        );
      },
      () => {
        // The API is not reachable: no account links.
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  if (!enabled) return null;

  return (
    <nav aria-label="Account" className="flex items-center gap-4">
      <Link href="/history" className="rounded-sm px-2 py-1 font-semibold underline underline-offset-4">
        History
      </Link>
      {username ? (
        <>
          <span className="text-sm text-ink-soft">{username}</span>
          <button
            type="button"
            onClick={() => {
              void logout().finally(() => setUsername(null));
            }}
            className="rounded-sm px-2 py-1 font-semibold underline underline-offset-4"
          >
            Sign out
          </button>
        </>
      ) : (
        <Link href="/sign-in" className="rounded-sm px-2 py-1 font-semibold underline underline-offset-4">
          Sign in
        </Link>
      )}
    </nav>
  );
}
