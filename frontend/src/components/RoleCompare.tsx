"use client";

import { useState } from "react";

import { type RoleRank, rankRoles } from "@/lib/api";

import { RoleRanking } from "./RoleRanking";

/**
 * "How does this resume fit the other roles?" The resume is scored against every curated role
 * in one pass. It is a preview: nothing is stored and no result is created.
 */
export function RoleCompare({ file }: { file: File }) {
  const [roles, setRoles] = useState<RoleRank[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(false);

  async function compare() {
    if (busy) return;
    setBusy(true);
    setProblem(false);
    try {
      setRoles(await rankRoles(file));
    } catch {
      setProblem(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="compare-roles-heading" className="mt-10 border-t border-rule pt-6">
      <h2 id="compare-roles-heading" className="m-0 mb-2 font-document text-2xl">
        How does this resume fit the other roles?
      </h2>
      <p className="m-0 mb-4 max-w-prose text-ink-soft">
        One pass over your resume, scored against every role the app knows. Nothing is saved.
      </p>
      <button
        type="button"
        onClick={compare}
        disabled={busy}
        className="rounded-sm bg-ink px-4 py-2 font-semibold text-white disabled:opacity-60"
      >
        {busy ? "Working" : "Compare with every role"}
      </button>

      {problem ? (
        <p role="alert" className="m-0 mt-4 text-alert">
          We could not read that file again. Please try again.
        </p>
      ) : null}

      {roles ? (
        <div className="mt-4">
          <RoleRanking roles={roles} />
        </div>
      ) : null}
    </section>
  );
}
