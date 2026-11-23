import type { RoleRank } from "@/lib/api";

/** Every curated role, scored against one resume, best first. */
export function RoleRanking({ roles }: { roles: RoleRank[] }) {
  if (roles.length === 0) {
    return <p className="m-0">No role scored above zero for this resume.</p>;
  }
  return (
    <ol className="m-0 list-none divide-y divide-rule border-y border-rule p-0">
      {roles.map((role) => (
        <li key={role.job_id} className="flex items-baseline justify-between gap-4 py-2">
          <span className="font-semibold">{role.title}</span>
          <span className="text-sm text-ink-soft">{role.score}% coverage</span>
        </li>
      ))}
    </ol>
  );
}
