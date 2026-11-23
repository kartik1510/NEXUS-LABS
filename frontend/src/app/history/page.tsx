"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { type AnalysisSummary, listAnalyses } from "@/lib/api";
import { authStatus } from "@/lib/auth";

function describeMoment(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export default function HistoryPage() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [rows, setRows] = useState<AnalysisSummary[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    authStatus().then(
      (status) => {
        if (cancelled) return;
        setEnabled(status.enabled);
        if (!status.enabled) return;
        listAnalyses().then(
          (loaded) => {
            if (!cancelled) setRows(loaded);
          },
          () => {
            if (!cancelled) setFailed(true);
          },
        );
      },
      () => {
        if (!cancelled) setEnabled(false);
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  if (enabled === false) {
    return (
      <div className="max-w-prose py-16">
        <h1 className="m-0 font-document text-4xl">No accounts here</h1>
        <p className="mt-4 text-ink-soft">
          This app runs without accounts, so it has no history to show. Every result is deleted
          when it expires.
        </p>
      </div>
    );
  }

  return (
    <div className="max-w-3xl py-10 md:py-14">
      <h1 className="m-0 font-document text-4xl md:text-5xl">Your results</h1>
      <p className="mt-3 text-ink-soft">
        The results you made, newest first. They are deleted when they expire.
      </p>

      {failed ? (
        <p role="alert" className="mt-6 border-l-4 border-alert bg-alert-wash px-4 py-3 text-alert">
          We could not load your history. Please try again.
        </p>
      ) : null}

      {rows === null && !failed ? (
        <p className="mt-6 text-ink-soft">Loading your results</p>
      ) : null}

      {rows !== null && rows.length === 0 ? (
        <p className="mt-6">
          No results yet.{" "}
          <Link href="/analyze" className="font-semibold underline underline-offset-4">
            Analyze a resume
          </Link>{" "}
          to make one.
        </p>
      ) : null}

      {rows !== null && rows.length > 0 ? (
        <ul className="m-0 mt-6 list-none divide-y divide-rule border-y border-rule p-0">
          {rows.map((row) => (
            <li key={row.id} className="flex flex-wrap items-baseline justify-between gap-4 py-3">
              <Link
                href={`/results/${row.id}`}
                className="font-semibold underline underline-offset-4"
              >
                {row.job_title}
              </Link>
              <span className="text-sm text-ink-soft">
                {row.score}% coverage — {describeMoment(row.created_at)}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
