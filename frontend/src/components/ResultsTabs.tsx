"use client";

import { type KeyboardEvent, useState } from "react";

import type { AnalysisCreated } from "@/lib/api";

import { ResumeTips } from "./ResumeTips";
import { Roadmap } from "./Roadmap";

const TABS = [
  { id: "roadmap", label: "Roadmap" },
  { id: "tips", label: "Resume tips" },
] as const;

type TabId = (typeof TABS)[number]["id"];

/** The two "what now" panels, as a tab pair so the page does not grow another long column. */
export function ResultsTabs({ analysis }: { analysis: AnalysisCreated }) {
  const [tab, setTab] = useState<TabId>("roadmap");

  function onTabKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const index = TABS.findIndex((entry) => entry.id === tab);
    const next = event.key === "ArrowRight" ? index + 1 : index - 1;
    setTab(TABS[(next + TABS.length) % TABS.length].id);
  }

  return (
    <div>
      <div role="tablist" aria-label="What to do next" className="mb-4 flex gap-6 border-b border-rule">
        {TABS.map((entry) => (
          <button
            key={entry.id}
            type="button"
            role="tab"
            id={`tab-${entry.id}`}
            aria-selected={tab === entry.id}
            aria-controls={`panel-${entry.id}`}
            tabIndex={tab === entry.id ? 0 : -1}
            onClick={() => setTab(entry.id)}
            onKeyDown={onTabKeyDown}
            className={`-mb-px border-b-4 py-2 font-semibold ${
              tab === entry.id ? "border-ink" : "border-transparent text-ink-soft hover:border-rule"
            }`}
          >
            {entry.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "roadmap" ? <Roadmap steps={analysis.roadmap ?? []} /> : null}
        {tab === "tips" ? <ResumeTips tips={analysis.tips} /> : null}
      </div>
    </div>
  );
}
