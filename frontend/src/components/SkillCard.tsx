import type { SkillResult, Status } from "@/lib/api";
import { formatWeight } from "@/lib/format";

import { EvidenceSnippet } from "./EvidenceSnippet";

// Confidence is carried by border style (solid, dashed, dotted), a text label and an icon, as
// well as colour, so it survives colour blindness and greyscale printing.
const STATUS: Record<Status, { label: string; border: string; text: string; icon: string }> = {
  matched: {
    label: "Matched",
    border: "border-solid border-matched",
    text: "text-matched",
    icon: "M5 13l4 4L19 7",
  },
  uncertain: {
    label: "Uncertain",
    border: "border-dashed border-uncertain",
    text: "text-uncertain",
    icon: "M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h.01",
  },
  potentially_missing: {
    label: "Potentially missing",
    border: "border-dotted border-missing",
    text: "text-missing",
    icon: "M6 12h12",
  },
};

export function SkillCard({ skill }: { skill: SkillResult }) {
  const status = STATUS[skill.status];
  const evidence = skill.evidence;
  return (
    <article className={`border-l-4 bg-white py-3 pl-4 pr-4 ${status.border}`}>
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="m-0 text-base font-semibold">{skill.name}</h3>
        <span className="shrink-0 text-sm text-ink-soft">
          weight <b className="font-semibold text-ink">{formatWeight(skill.weight)}</b>
        </span>
      </div>
      <p className={`m-0 mt-0.5 flex items-center gap-1.5 text-sm font-semibold ${status.text}`}>
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d={status.icon} />
        </svg>
        <span>{status.label}</span>
      </p>
      {evidence && evidence.method === "keyword" ? (
        <blockquote className="m-0 mt-2 font-document text-base leading-snug">
          <EvidenceSnippet snippet={evidence.snippet} start={evidence.start} end={evidence.end} />
        </blockquote>
      ) : null}
      {evidence && evidence.method === "semantic" ? (
        <div className="mt-2">
          <blockquote className="m-0 font-document text-base leading-snug">{evidence.snippet}</blockquote>
          <p className="m-0 mt-1 text-sm text-ink-soft">
            Closest sentence in your resume (similarity {(evidence.similarity ?? 0).toFixed(2)}). No exact keyword was found.
          </p>
        </div>
      ) : null}
      {!evidence ? (
        <p className="m-0 mt-2 text-sm text-ink-soft">No keyword found. This does not prove you lack it.</p>
      ) : null}
    </article>
  );
}
