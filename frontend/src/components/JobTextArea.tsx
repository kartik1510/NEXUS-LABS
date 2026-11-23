/** Paste the text of a job posting. Limits mirror the API's (MAX_JOB_TEXT_CHARS). */

export const MAX_JOB_TEXT = 20_000;
export const MIN_JOB_TEXT = 20;

type Props = {
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
};

export function JobTextArea({ value, onChange, disabled = false }: Props) {
  const tooShort = value.length > 0 && value.trim().length < MIN_JOB_TEXT;
  return (
    <div>
      <label htmlFor="job-text" className="block font-semibold">
        Job description
      </label>
      <p id="job-text-help" className="mb-2 text-sm text-ink-soft">
        Paste the text of a job posting. We find the skills it mentions and weigh them equally. The text itself is not kept.
      </p>
      <textarea
        id="job-text"
        aria-describedby="job-text-help job-text-count"
        value={value}
        rows={9}
        maxLength={MAX_JOB_TEXT}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        className="w-full resize-y rounded-sm border-2 border-ink/40 bg-white px-3 py-3 text-base hover:border-ink disabled:opacity-60"
      />
      <div id="job-text-count" className="mt-1 flex justify-between gap-4 text-sm text-ink-soft">
        <span>{tooShort ? `Paste at least ${MIN_JOB_TEXT} characters.` : ""}</span>
        <span>
          {value.length} / {MAX_JOB_TEXT}
        </span>
      </div>
    </div>
  );
}
