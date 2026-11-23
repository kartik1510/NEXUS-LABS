import type { SkillResult, Status } from "@/lib/api";

import { SkillCard } from "./SkillCard";

type Props = {
  skills: SkillResult[];
  matcherMode: "keyword" | "hybrid";
};

const COLUMNS: { status: Status; title: string }[] = [
  { status: "matched", title: "Matched" },
  { status: "uncertain", title: "Uncertain" },
  { status: "potentially_missing", title: "Potentially missing" },
];

function emptyMessage(status: Status, mode: Props["matcherMode"]): string {
  if (status === "matched") return "No skills matched.";
  if (status === "potentially_missing") return "Nothing is flagged as missing.";
  return mode === "keyword"
    ? "Semantic matching is off, so no skills are marked uncertain. Hybrid mode lists skills described without their usual keyword."
    : "No uncertain skills.";
}

/** Three ruled columns, not a grid of cards: the border style on each skill encodes confidence. */
export function SkillBoard({ skills, matcherMode }: Props) {
  return (
    <div className="grid gap-8 md:grid-cols-3 md:gap-0">
      {COLUMNS.map(({ status, title }, index) => {
        const inColumn = skills.filter((skill) => skill.status === status);
        const headingId = `column-${status}`;
        return (
          <section
            key={status}
            aria-labelledby={headingId}
            className={`md:px-5 ${index === 0 ? "md:pl-0" : "md:border-l md:border-rule"} ${index === COLUMNS.length - 1 ? "md:pr-0" : ""}`}
          >
            <h2 id={headingId} className="m-0 mb-3 font-document text-2xl">
              {title} <span className="text-lg text-ink-soft">{inColumn.length}</span>
            </h2>
            {inColumn.length === 0 ? (
              <p className="m-0 text-sm text-ink-soft">{emptyMessage(status, matcherMode)}</p>
            ) : (
              <div className="grid gap-3">
                {inColumn.map((skill) => (
                  <SkillCard key={skill.skill_id} skill={skill} />
                ))}
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}
