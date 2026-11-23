"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, type KeyboardEvent, useCallback, useEffect, useState } from "react";

import { Dropzone } from "@/components/Dropzone";
import { RoleCompare } from "@/components/RoleCompare";
import { JobTextArea, MIN_JOB_TEXT } from "@/components/JobTextArea";
import { RoleSelect } from "@/components/RoleSelect";
import { SubmitButton } from "@/components/SubmitButton";
import { ApiRequestError, type JobSummary, createAnalysis, listJobs } from "@/lib/api";
import { type ClientErrorCode, friendlyMessage } from "@/lib/errors";
import { saveAnalysis } from "@/lib/storage";

export default function AnalyzePage() {
  const router = useRouter();
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [jobsFailed, setJobsFailed] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState("");
  const [mode, setMode] = useState<"role" | "text">("role");
  const [jobText, setJobText] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ClientErrorCode | null>(null);

  const loadJobs = useCallback(() => {
    let cancelled = false;
    setJobs(null);
    setJobsFailed(false);
    listJobs().then(
      (loaded) => {
        if (!cancelled) setJobs(loaded);
      },
      (failure: unknown) => {
        if (cancelled) return;
        setProblem(failure instanceof ApiRequestError ? failure.code : "internal_error");
        setJobsFailed(true);
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => loadJobs(), [loadJobs]);

  const roleReady = mode === "role" ? jobId !== "" : jobText.trim().length >= MIN_JOB_TEXT;

  function onTabKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      setMode((current) => (current === "role" ? "text" : "role"));
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !roleReady || busy) return;
    setBusy(true);
    setProblem(null);
    try {
      const analysis = await createAnalysis(
        mode === "role" ? { resume: file, jobId } : { resume: file, jobText: jobText.trim() },
      );
      saveAnalysis(analysis);
      router.push(`/results/${analysis.id}`);
    } catch (failure) {
      setProblem(failure instanceof ApiRequestError ? failure.code : "internal_error");
      setBusy(false);
    }
  }

  return (
    <div className="max-w-2xl py-10 md:py-14">
      <h1 className="m-0 font-document text-4xl md:text-5xl">Analyze your resume</h1>
      <p className="mt-3 text-ink-soft">Choose your resume and the role you want. The result opens on the next page.</p>

      <form onSubmit={onSubmit} className="mt-8 grid gap-6" noValidate>
        <Dropzone
          file={file}
          onFile={(chosen) => {
            setFile(chosen);
            setProblem(null);
          }}
          onClear={() => setFile(null)}
          onError={(code) => setProblem(code)}
        />
        <div>
          <div role="tablist" aria-label="How to choose the role" className="mb-4 flex gap-6 border-b border-rule">
            {(
              [
                ["role", "Choose a role"],
                ["text", "Paste a job description"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="tab"
                id={`tab-${value}`}
                aria-selected={mode === value}
                aria-controls={`panel-${value}`}
                tabIndex={mode === value ? 0 : -1}
                onClick={() => setMode(value)}
                onKeyDown={onTabKeyDown}
                className={`-mb-px border-b-4 py-2 font-semibold ${
                  mode === value ? "border-ink" : "border-transparent text-ink-soft hover:border-rule"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <div role="tabpanel" id={`panel-${mode}`} aria-labelledby={`tab-${mode}`}>
            {mode === "role" ? (
              <RoleSelect jobs={jobs} value={jobId} onChange={setJobId} disabled={busy} />
            ) : (
              <JobTextArea value={jobText} onChange={setJobText} disabled={busy} />
            )}
          </div>
        </div>

        {problem ? (
          <div role="alert" className="border-l-4 border-alert bg-alert-wash px-4 py-3 text-alert">
            <p className="m-0 font-semibold">{friendlyMessage(problem)}</p>
            {jobsFailed ? (
              <button
                type="button"
                onClick={() => {
                  setProblem(null);
                  loadJobs();
                }}
                className="mt-2 rounded-sm text-sm font-semibold underline underline-offset-4"
              >
                Try again
              </button>
            ) : null}
          </div>
        ) : null}

        <div>
          <SubmitButton busy={busy} disabled={!file || !roleReady} />
        </div>
      </form>

      <p className="mt-8 max-w-prose text-sm text-ink-soft">
        Your resume is read on this machine. Only the sentences that back a result are kept, and they are deleted
        automatically.
      </p>

      {file ? <RoleCompare file={file} /> : null}
    </div>
  );
}
