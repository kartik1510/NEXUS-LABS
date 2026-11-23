# Requirements

Source: `docs/skillbridge-implementation-plan.pdf` (SkillBridge AI, Full Implementation Plan).

## Goal

Let a student upload a resume, pick a target role, and read an evidence-backed skill-gap report,
locally, without a login, with every number traceable to a function and to a resume sentence.

## Users

Primary: students preparing for a first technical role. Secondary (Phase D): faculty or placement
staff reviewing anonymised batches.

## Functional requirements

| Id | Requirement | Phase |
| --- | --- | --- |
| F1 | Upload a PDF or DOCX (10 MB, 40 pages) with safety checks; scanned PDFs return `no_text_layer` | A |
| F2 | Choose from curated roles; each role has weighted required skills that sum to 1.0 | A |
| F3 | Keyword extraction with aliases, longest match and negation cues, one hit per skill with its sentence | A |
| F4 | Coverage score (0-100), `matched` / `potentially_missing` per skill, each with evidence | A |
| F5 | Top five learning resources ranked by the weight of the gaps they cover | A |
| F6 | Home, Analyze and Results screens; installable as an app | A |
| F7 | Paste a job description; reload a result by link; delete a result; list the taxonomy | B |
| F8 | At least six roles, 150+ skills, 40+ resources, 30+ labelled evaluation cases | B |
| F9 | What-if simulator, best-fit roles, learning roadmap, resume tips, category chart | B |
| F10 | Semantic tier with an `uncertain` status and a separate, labelled "potential" score | C |
| F11 | Keyword versus hybrid comparison with confidence intervals on a held-out test split | C |
| F12 | Authentication, per-user history, PDF export, mentor cohort view, usability study | D |

## Non-functional requirements

Privacy: raw resume text is never stored or logged; results expire. Security: loopback binding,
non-root containers, validation by magic bytes, size and page count. Quality: strict typing,
unit, API, frontend, regression and end-to-end tests. Explainability: the formula is shown on every
result. Accessibility: keyboard-operable controls, visible focus, readable contrast, plain-language
errors.

## Non-goals

Job-board scraping, paid inference APIs, Redis/Celery/Kubernetes, claims about hiring outcomes,
any accuracy claim before at least 30 independently labelled cases exist, generative explanations.

## Status

See `README.md` for what is built and verified, and `docs/ml_evaluation.md` for results.
