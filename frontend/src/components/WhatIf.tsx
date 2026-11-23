"use client";

import { type FormEvent, useState } from "react";

import { type Gap, type WhatIf as WhatIfOutcome, whatIf } from "@/lib/api";

/**
 * "What if I had this skill?" The answer comes from the server, so it is the same number the
 * result itself would show, not an estimate made in the browser.
 */
export function WhatIf({ analysisId, gaps }: { analysisId: string; gaps: Gap[] }) {
  const [skillId, setSkillId] = useState("");
  const [outcome, setOutcome] = useState<WhatIfOutcome | null>(null);
  const [problem, setProblem] = useState(false);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!skillId || busy) return;
    setBusy(true);
    setProblem(false);
    setOutcome(null);
    try {
      setOutcome(await whatIf(analysisId, skillId));
    } catch {
      setProblem(true);
    } finally {
      setBusy(false);
    }
  }

  if (gaps.length === 0) return null;

  /** The name of a skill, so the sentence reads "Add Docker", not "Add docker". */
  function nameOf(skillId: string): string {
    return gaps.find((gap) => gap.skill_id === skillId)?.name ?? skillId;
  }

  return (
    <div className="mt-6 border-t border-rule pt-4">
      <h3 className="m-0 mb-3 font-document text-lg">What if I had one of these?</h3>
      <form onSubmit={onSubmit} className="grid gap-3">
        <div>
          <label htmlFor="what-if-skill" className="mb-1 block font-semibold">
            What if I add
          </label>
          <select
            id="what-if-skill"
            value={skillId}
            onChange={(event) => {
              setSkillId(event.target.value);
              setOutcome(null);
              setProblem(false);
            }}
            className="w-full rounded-sm border border-rule bg-white px-3 py-2"
          >
            <option value="">Choose a skill</option>
            {gaps.map((gap) => (
              <option key={gap.skill_id} value={gap.skill_id}>
                {gap.name}
              </option>
            ))}
          </select>
        </div>
        <button
          type="submit"
          disabled={!skillId || busy}
          className="justify-self-start rounded-sm bg-ink px-4 py-2 font-semibold text-white disabled:opacity-60"
        >
          {busy ? "Working" : "Show the new score"}
        </button>
      </form>

      {outcome ? (
        <p className="m-0 mt-4 font-semibold">
          {outcome.delta === 0
            ? `Add ${nameOf(outcome.added_skill_id)}: the coverage stays at ${outcome.before}, so this skill changes nothing for this role.`
            : `Add ${nameOf(outcome.added_skill_id)}: ${outcome.before} to ${outcome.after} (+${outcome.delta} points).`}
        </p>
      ) : null}

      {problem ? (
        <p role="alert" className="m-0 mt-4 text-alert">
          We could not work that out. Please try again.
        </p>
      ) : null}
    </div>
  );
}
