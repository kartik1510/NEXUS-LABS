import { type AnalysisCreated, analysisPdfUrl } from "@/lib/api";

import { CategoryRadar } from "./CategoryRadar";
import { DisclaimerStrip } from "./DisclaimerStrip";
import { FormulaPanel } from "./FormulaPanel";
import { GapList } from "./GapList";
import { ResourceCard } from "./ResourceCard";
import { ResultsTabs } from "./ResultsTabs";
import { ScoreGauge } from "./ScoreGauge";
import { SkillBoard } from "./SkillBoard";
import { WhatIf } from "./WhatIf";

function describeMoment(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function ResultsView({ analysis }: { analysis: AnalysisCreated }) {
  const matched = analysis.skills.filter((skill) => skill.status === "matched").length;
  const skillNames = Object.fromEntries(analysis.skills.map((skill) => [skill.skill_id, skill.name]));
  const showPotential = analysis.matcher_mode === "hybrid" && analysis.potential_score !== null && analysis.potential_score !== undefined;

  return (
    <article className="grid gap-10">
      <header>
        <h1 className="m-0 font-document text-4xl leading-tight md:text-5xl">{analysis.job_title}</h1>
        <p className="m-0 mt-2 text-sm text-ink-soft">
          Analyzed {describeMoment(analysis.created_at)}. Stored until {describeMoment(analysis.expires_at)}, then deleted.
        </p>
        <p className="m-0 mt-3">
          <a
            href={analysisPdfUrl(analysis.id)}
            download
            className="rounded-sm px-2 py-1 font-semibold underline underline-offset-4"
          >
            Download PDF
          </a>
          <span className="ml-2 text-sm text-ink-soft">
            A copy to send to a mentor. It holds the same evidence, and nothing else.
          </span>
        </p>
      </header>

      <section aria-label="Coverage" className="grid items-start gap-8 sm:grid-cols-[auto_1fr]">
        <div className="flex flex-wrap gap-8">
          <ScoreGauge label="Coverage" value={analysis.score} />
          {showPotential ? <ScoreGauge label="Potential coverage" value={analysis.potential_score ?? 0} estimate /> : null}
        </div>
        <div className="max-w-prose">
          <p className="m-0 font-document text-2xl leading-snug">
            Your resume shows {matched} of the {analysis.skills.length} skills this role asks for.
          </p>
          <p className="m-0 mt-2 text-ink-soft">
            Coverage is the weighted share of those skills that have a keyword in your resume. Each skill below shows the sentence it came from.
          </p>
          <div className="mt-4">
            <FormulaPanel analysis={analysis} />
          </div>
        </div>
      </section>

      <DisclaimerStrip />

      <SkillBoard skills={analysis.skills} matcherMode={analysis.matcher_mode} />

      <section aria-labelledby="gaps-heading" className="grid gap-8 md:grid-cols-2">
        <div>
          <h2 id="gaps-heading" className="m-0 mb-3 font-document text-2xl">
            Biggest gaps first
          </h2>
          <GapList gaps={analysis.gaps} />
          <WhatIf analysisId={analysis.id} gaps={analysis.gaps} />
        </div>
        <div>
          <h2 className="m-0 mb-3 font-document text-2xl">Where to learn them</h2>
          {analysis.resources.length === 0 ? (
            <p className="m-0 text-ink-soft">No resources are listed for these skills yet.</p>
          ) : (
            analysis.resources.map((resource) => (
              <ResourceCard key={resource.id} resource={resource} skillNames={skillNames} />
            ))
          )}
        </div>
      </section>

      <section aria-labelledby="next-heading" className="grid gap-8 md:grid-cols-2">
        <div>
          <h2 id="next-heading" className="m-0 mb-3 font-document text-2xl">
            What to do next
          </h2>
          <ResultsTabs analysis={analysis} />
        </div>
        <div>
          <h2 className="m-0 mb-3 font-document text-2xl">Coverage by category</h2>
          <p className="m-0 mb-3 text-ink-soft">
            The same coverage, split by the kind of skill the role asks for.
          </p>
          <CategoryRadar coverage={analysis.category_coverage ?? {}} />
        </div>
      </section>
    </article>
  );
}
