import type { Analysis, SkillResult } from "@/lib/api";

/** A complete analysis. Typed against the generated API types, so schema drift breaks `tsc`. */
export const sampleAnalysis: Analysis = {
  id: "5b0d3c1e-2f6a-4c8e-9a41-0d7a1b6c2e11",
  job_id: "junior-backend-engineer",
  job_title: "Junior Backend Engineer",
  score: 80,
  potential_score: null,
  matcher_mode: "keyword",
  parser_version: "1",
  taxonomy_version: "2026.11.23",
  created_at: "2026-11-23T12:00:00Z",
  expires_at: "2026-11-24T12:00:00Z",
  skills: [
    {
      skill_id: "python",
      name: "Python",
      category: "language",
      status: "matched",
      weight: 0.25,
      evidence: {
        snippet: "Skills: Python, SQL, PostgreSQL, Git",
        start: 8,
        end: 14,
        method: "keyword",
        similarity: null,
      },
    },
    {
      skill_id: "sql",
      name: "SQL",
      category: "language",
      status: "matched",
      weight: 0.15,
      evidence: {
        snippet: "Skills: Python, SQL, PostgreSQL, Git",
        start: 16,
        end: 19,
        method: "keyword",
        similarity: null,
      },
    },
    {
      skill_id: "linux",
      name: "Linux",
      category: "devops",
      status: "potentially_missing",
      weight: 0.05,
      evidence: null,
    },
    {
      skill_id: "ci-cd",
      name: "CI/CD",
      category: "devops",
      status: "potentially_missing",
      weight: 0.05,
      evidence: null,
    },
  ],
  gaps: [
    { skill_id: "linux", name: "Linux", weight: 0.05 },
    { skill_id: "ci-cd", name: "CI/CD", weight: 0.05 },
  ],
  resources: [
    {
      id: "res-008",
      title: "The Linux command line for beginners (Ubuntu)",
      url: "https://ubuntu.com/tutorials/command-line-for-beginners",
      level: "beginner",
      type: "course",
      covered_skill_ids: ["linux"],
      gap_weight: 0.05,
    },
  ],
};

/** An uncertain skill with semantic evidence (hybrid mode). */
export const uncertainSkill: SkillResult = {
  skill_id: "docker",
  name: "Docker",
  category: "devops",
  status: "uncertain",
  weight: 0.08,
  evidence: {
    snippet: "Packaged the service so it runs the same on every laptop.",
    start: 0,
    end: 57,
    method: "semantic",
    similarity: 0.81,
  },
};

export const hybridAnalysis: Analysis = {
  ...sampleAnalysis,
  matcher_mode: "hybrid",
  potential_score: 84,
  skills: [...sampleAnalysis.skills, uncertainSkill],
};
