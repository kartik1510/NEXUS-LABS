import type { RoadmapStep } from "@/lib/api";
import { formatWeight } from "@/lib/format";

/**
 * The gaps in the order they should be learned. A skill the role does not ask for is still
 * listed when something else needs it first, marked as a prerequisite.
 */
export function Roadmap({ steps }: { steps: RoadmapStep[] }) {
  if (steps.length === 0) {
    return (
      <p className="m-0">
        Nothing to learn for this role: every skill it asks for has a keyword or a close sentence in your resume.
      </p>
    );
  }
  return (
    <ol className="m-0 list-none divide-y divide-rule border-y border-rule p-0">
      {steps.map((step, index) => (
        <li key={step.skill_id} className="flex flex-wrap items-baseline justify-between gap-4 py-2">
          <span className="flex items-baseline gap-3">
            <span aria-hidden="true" className="w-5 text-sm tabular-nums text-ink-soft">
              {index + 1}
            </span>
            <span className="font-semibold">{step.name}</span>
          </span>
          <span className="text-sm text-ink-soft">
            {step.required
              ? `This role asks for it (${formatWeight(step.weight)})`
              : "A prerequisite to learn first"}
          </span>
        </li>
      ))}
    </ol>
  );
}
