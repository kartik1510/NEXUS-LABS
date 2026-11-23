type Props = {
  busy: boolean;
  disabled: boolean;
};

export function SubmitButton({ busy, disabled }: Props) {
  return (
    <button
      type="submit"
      disabled={disabled || busy}
      aria-busy={busy}
      className="inline-flex items-center gap-3 rounded-sm bg-ink px-6 py-3 text-base font-semibold text-white transition-opacity hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-50"
    >
      {busy ? (
        <svg className="h-4 w-4 animate-spin motion-reduce:animate-none" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="3" opacity="0.3" />
          <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
        </svg>
      ) : null}
      {busy ? "Analyzing resume" : "Analyze resume"}
    </button>
  );
}
