"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { DeleteResult } from "@/components/DeleteResult";
import { ResultsView } from "@/components/ResultsView";
import { ApiRequestError, type AnalysisCreated, getAnalysis } from "@/lib/api";
import { type ClientErrorCode, friendlyMessage } from "@/lib/errors";
import { isAnalysisId, loadAnalysis, removeAnalysis, saveAnalysis } from "@/lib/storage";

type View =
  | { state: "loading" }
  | { state: "missing" }
  | { state: "expired" }
  | { state: "error"; code: ClientErrorCode }
  | { state: "ready"; analysis: AnalysisCreated };

function AnalyzeLink({ children }: { children: string }) {
  return (
    <Link href="/analyze" className="mt-6 inline-block rounded-sm bg-ink px-6 py-3 font-semibold text-white hover:bg-ink-soft">
      {children}
    </Link>
  );
}

export default function ResultsPage({ params }: { params: { id: string } }) {
  const router = useRouter();
  const [view, setView] = useState<View>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const { id } = params;

  useEffect(() => {
    let cancelled = false;
    const cached = loadAnalysis(id);
    if (cached) {
      setView({ state: "ready", analysis: cached });
      return;
    }
    if (!isAnalysisId(id)) {
      setView({ state: "missing" });
      return;
    }
    setView({ state: "loading" });
    getAnalysis(id).then(
      (analysis) => {
        if (cancelled) return;
        saveAnalysis(analysis); // so a refresh in this tab needs no request
        setView({ state: "ready", analysis });
      },
      (failure: unknown) => {
        if (cancelled) return;
        const code = failure instanceof ApiRequestError ? failure.code : "internal_error";
        if (code === "not_found") setView({ state: "missing" });
        else if (code === "expired") setView({ state: "expired" });
        else setView({ state: "error", code });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [id, attempt]);

  if (view.state === "loading") {
    return <p className="py-16 text-ink-soft">Loading result</p>;
  }
  if (view.state === "missing") {
    return (
      <div className="max-w-prose py-16">
        <h1 className="m-0 font-document text-4xl">We can&rsquo;t find this result</h1>
        <p className="mt-4 text-ink-soft">
          It may have been deleted, or it may have expired: results are kept for a limited time. Run the analysis again to get a fresh one.
        </p>
        <AnalyzeLink>Analyze a resume</AnalyzeLink>
      </div>
    );
  }
  if (view.state === "expired") {
    return (
      <div className="max-w-prose py-16">
        <h1 className="m-0 font-document text-4xl">This result has expired</h1>
        <p className="mt-4 text-ink-soft">{friendlyMessage("expired")}</p>
        <AnalyzeLink>Analyze a resume</AnalyzeLink>
      </div>
    );
  }
  if (view.state === "error") {
    return (
      <div className="max-w-prose py-16">
        <div role="alert" className="border-l-4 border-alert bg-alert-wash px-4 py-3 text-alert">
          <p className="m-0 font-semibold">{friendlyMessage(view.code)}</p>
          <button
            type="button"
            onClick={() => setAttempt((n) => n + 1)}
            className="mt-2 rounded-sm text-sm font-semibold underline underline-offset-4"
          >
            Try again
          </button>
        </div>
      </div>
    );
  }
  return (
    <div className="py-10 md:py-14">
      <ResultsView analysis={view.analysis} />
      <div className="mt-12 border-t border-rule pt-6">
        <DeleteResult
          analysisId={view.analysis.id}
          onDeleted={() => {
            removeAnalysis(view.analysis.id);
            router.push("/analyze");
          }}
        />
      </div>
    </div>
  );
}
