"use client";

import { type DragEvent, type KeyboardEvent, useRef, useState } from "react";

import { type ErrorCode } from "@/lib/errors";
import { formatBytes } from "@/lib/format";

export const MAX_FILE_BYTES = 10 * 1024 * 1024;

const EXTENSIONS = [".pdf", ".docx"];
// Browsers report an empty or generic type for some files, so those are allowed through; the
// server checks the real file signature anyway. A clearly wrong type (an image) is rejected.
const ACCEPTED_TYPES = new Set([
  "application/pdf",
  "application/x-pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/octet-stream",
  "",
]);

/** Client-side first line of defence; returns the error code to show, or null if fine. */
export function validateResumeFile(file: File): ErrorCode | null {
  const name = file.name.toLowerCase();
  if (!EXTENSIONS.some((extension) => name.endsWith(extension))) return "unsupported_format";
  if (!ACCEPTED_TYPES.has(file.type)) return "unsupported_format";
  if (file.size > MAX_FILE_BYTES) return "file_too_large";
  return null;
}

type Props = {
  file: File | null;
  onFile: (file: File) => void;
  onClear: () => void;
  onError: (code: ErrorCode) => void;
};

export function Dropzone({ file, onFile, onClear, onError }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  function receive(chosen: File | undefined) {
    if (!chosen) return;
    const problem = validateResumeFile(chosen);
    if (problem) onError(problem);
    else onFile(chosen);
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      input.current?.click();
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    receive(event.dataTransfer?.files?.[0]);
  }

  return (
    <div>
      <input
        ref={input}
        type="file"
        className="sr-only"
        tabIndex={-1}
        aria-label="Resume file"
        accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        onChange={(event) => {
          const chosen = event.target.files?.[0];
          event.target.value = ""; // lets the same file be chosen again after removing it
          receive(chosen);
        }}
      />
      <div
        role="button"
        tabIndex={0}
        onClick={() => input.current?.click()}
        onKeyDown={onKeyDown}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`cursor-pointer rounded-sm border-2 border-dashed px-6 py-10 text-left transition-colors ${
          dragging ? "border-ink bg-white" : "border-ink/40 bg-white/60 hover:border-ink hover:bg-white"
        }`}
      >
        <p className="font-document text-xl">
          {file ? "Choose a different file" : "Drop your resume here, or choose a file"}
        </p>
        <p className="mt-1 text-sm text-ink-soft">PDF or Word (.docx), up to 10 MB.</p>
      </div>
      {file ? (
        <div className="mt-3 flex items-center justify-between gap-4 border-l-4 border-matched bg-white px-4 py-3">
          <p className="min-w-0">
            <span className="block truncate font-semibold">{file.name}</span>
            <span className="text-sm text-ink-soft">{formatBytes(file.size)}</span>
          </p>
          <button
            type="button"
            onClick={onClear}
            className="shrink-0 rounded-sm px-2 py-1 text-sm font-semibold underline underline-offset-4 hover:bg-paper"
          >
            Remove
          </button>
        </div>
      ) : null}
    </div>
  );
}
