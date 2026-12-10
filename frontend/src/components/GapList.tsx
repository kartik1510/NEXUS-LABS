import type { Gap } from "@/lib/api";
import { formatWeight } from "@/lib/format";

/** Gaps ordered by role weight, so the first one is the one worth fixing first. */
export function GapList({ gaps }: { gaps: Gap[] }) {
  if (gaps.length === 0) {
    return <p className="m-0">No gaps found: every skill this role asks for has a keyword or a close sentence in your resume.</p>;
  }
  const ordered = [...gaps].sort((a, b) => b.weight - a.weight || a.name.localeCompare(b.name));
  return (
    <ul className="m-0 list-none divide-y divide-rule border-y border-rule p-0">
      {ordered.map((gap) => (
        <li key={gap.skill_id} className="flex items-baseline justify-between gap-4 py-2">
          <span className="font-semibold">{gap.name}</span>
          <span className="text-sm text-ink-soft">{formatWeight(gap.weight)} of this role</span>
        </li>
      ))}
    </ul>
  );
}
