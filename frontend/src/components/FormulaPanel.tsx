"use client";

import { useId, useState } from "react";

import type { Analysis } from "@/lib/api";
import { clampPercent } from "@/lib/format";

/** Collapsible: shows the published formula filled in with this result's own numbers. */
export function FormulaPanel({ analysis }: { analysis: Analysis }) {
  const [open, setOpen] = useState(false);
  const bodyId = useId();

  const total = analysis.skills.reduce((sum, skill) => sum + skill.weight, 0);
  const matched = analysis.skills.filter((skill) => skill.status === "matched");
  const earned = matched.reduce((sum, skill) => sum + skill.weight, 0);
  const result = total > 0 ? Number(((100 * earned) / total).toFixed(1)) : 0;

  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={() => setOpen((value) => !value)}
        className="rounded-sm text-sm font-semibold underline underline-offset-4"
      >
        How is coverage calculated?
      </button>
      <div id={bodyId} data-testid="formula-body" hidden={!open} className="mt-3 max-w-prose border-l-4 border-ink/30 pl-4 text-sm">
        <p className="m-0 font-document text-lg">
          coverage = 100 × (weight of matched skills) ÷ (weight of all required skills)
        </p>
        <p className="m-0 mt-2">
          For this result: 100 × {earned.toFixed(2)} ÷ {total.toFixed(2)} = {result}
          {Number.isInteger(result) ? null : `, shown as ${clampPercent(result)}%`}
        </p>
        <p className="m-0 mt-2">
          Each skill counts once, at the weight this role gives it. A skill is matched when its name or a known alias
          appears in your resume and is not negated (for example &ldquo;no experience with Docker&rdquo;). The score
          counts keywords; it does not measure how well you know a skill.
        </p>
        {analysis.matcher_mode === "hybrid" ? (
          <p className="m-0 mt-2">
            Potential coverage gives each uncertain skill half of its weight on top of the matched skills.
          </p>
        ) : null}
      </div>
    </div>
  );
}
