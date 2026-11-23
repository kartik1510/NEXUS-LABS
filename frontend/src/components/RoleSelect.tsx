import type { JobSummary } from "@/lib/api";

type Props = {
  jobs: JobSummary[] | null;
  value: string;
  onChange: (jobId: string) => void;
  disabled?: boolean;
};

export function RoleSelect({ jobs, value, onChange, disabled = false }: Props) {
  return (
    <div>
      <label htmlFor="role" className="block font-semibold">
        Role
      </label>
      <p id="role-help" className="mb-2 text-sm text-ink-soft">
        Each role lists the skills it asks for and how much each one counts.
      </p>
      <select
        id="role"
        aria-describedby="role-help"
        value={value}
        disabled={disabled || jobs === null}
        onChange={(event) => onChange(event.target.value)}
        className="w-full rounded-sm border-2 border-ink/40 bg-white px-3 py-3 text-base hover:border-ink disabled:opacity-60"
      >
        <option value="">{jobs === null ? "Loading roles..." : "Choose a role"}</option>
        {(jobs ?? []).map((job) => (
          <option key={job.id} value={job.id}>
            {job.title}
          </option>
        ))}
      </select>
    </div>
  );
}
