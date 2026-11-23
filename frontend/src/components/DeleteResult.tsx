"use client";

import { useState } from "react";

import { ApiRequestError, deleteAnalysis } from "@/lib/api";
import { type ClientErrorCode, friendlyMessage } from "@/lib/errors";

type Props = {
  analysisId: string;
  /** Called after the server confirms the delete. */
  onDeleted: () => void;
};

/** Two-step delete: ask first, then remove it from the server. */
export function DeleteResult({ analysisId, onDeleted }: Props) {
  const [step, setStep] = useState<"idle" | "confirm" | "busy">("idle");
  const [problem, setProblem] = useState<ClientErrorCode | null>(null);

  async function confirmDelete() {
    setStep("busy");
    setProblem(null);
    try {
      await deleteAnalysis(analysisId);
      onDeleted();
    } catch (failure) {
      if (failure instanceof ApiRequestError && failure.code === "not_found") {
        // Already gone (deleted in another tab, expired, or an earlier click whose answer was
        // lost). The person wanted it removed and it is, so this is success, not an error.
        onDeleted();
        return;
      }
      setProblem(failure instanceof ApiRequestError ? failure.code : "internal_error");
      setStep("confirm");
    }
  }

  if (step === "idle") {
    return (
      <button
        type="button"
        onClick={() => setStep("confirm")}
        className="rounded-sm text-sm font-semibold text-alert underline underline-offset-4"
      >
        Delete this result
      </button>
    );
  }
  return (
    <div className="max-w-prose border-l-4 border-alert bg-alert-wash px-4 py-3">
      <p className="m-0 font-semibold">Delete this result now? It is removed from the server and cannot be undone.</p>
      {problem ? (
        <p role="alert" className="m-0 mt-2 text-sm text-alert">
          {friendlyMessage(problem)}
        </p>
      ) : null}
      <div className="mt-3 flex gap-4">
        <button
          type="button"
          disabled={step === "busy"}
          onClick={confirmDelete}
          className="rounded-sm bg-alert px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
        >
          Yes, delete it
        </button>
        <button
          type="button"
          disabled={step === "busy"}
          onClick={() => {
            setStep("idle");
            setProblem(null);
          }}
          className="rounded-sm px-2 py-2 text-sm font-semibold underline underline-offset-4"
        >
          Keep it
        </button>
      </div>
    </div>
  );
}
