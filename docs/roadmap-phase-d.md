# Follow-ups: what is built, and what still needs people

Phases A, B (core) and C are built and verified (see `README.md`). The five Phase B extras and
the buildable parts of Phase D are built too. This document says what is left, with enough
design detail to pick each item up, and the decisions that need the team.

## Built since the first plan

| Feature | Where it lives | Notes |
| --- | --- | --- |
| What-if simulator | `GET /analyses/{id}/what-if?add=<skill_id>` | A pure function over the stored evidence, so "before" is the number the result already shows. |
| Best-fit roles | `POST /analyses/rank-roles` | One resume against every role, best first. A preview: nothing is stored. |
| Learning roadmap | `roadmap` on the result | Gaps by weight, with an unmet prerequisite first (SQL before PostgreSQL). |
| Resume tips | `tips` on the upload response | Five rule-based checks. They need the resume text, so a reload has none. |
| Category chart | `category_coverage` on the result | Weighted coverage per category, drawn as a hand-made SVG radar. |
| PDF export | `GET /analyses/{id}/pdf` | Built from the response model alone, so it cannot hold more than the result does. |
| Accounts and history | `ENABLE_AUTH=true` | Off by default. See the threat model for what accounts do and do not give you. |

The design of each of these, and the tests that pin them, are in
[`docs/superpowers/plans/2026-11-23-nexuslabs-phase-d.md`](superpowers/plans/2026-11-23-nexuslabs-phase-d.md).

## Decisions that need the team

1. **Next.js version.** The spec mandates Next.js 14, whose last release has published advisories
   (some critical) fixed only in 15.5.x and 16.x. Upgrading is small for this app but is a change
   to the specified stack (`params` becomes a Promise, React 19). Recommended before any
   deployment beyond localhost. See `docs/threat_model.md`.
2. **The API image with the model has never been built.** `docker compose up --build` was run end
   to end (PostgreSQL 16, migration, seed, analysis, accounts) while the model was still left out.
   The image now always includes about a GB of CPU-only PyTorch and has not been built since.
3. **Independent labels.** The evaluation is "preliminary" until two people label cases
   independently and Cohen's kappa is recorded in `data/eval/labels.json`
   (`annotators`, `cohens_kappa`); the warning then disappears by itself. Real, consented resumes
   would also make the keyword-versus-hybrid comparison meaningful (current test split: 10 cases).
4. **Open questions from the plan (section 9):** real milestone and submission dates, which three
   roles are wanted, whether the faculty guide wants the semantic comparison or the full product as
   the main evaluation, and the demo machine and OS.

## Still to build

Each reuses the existing explainable pipeline; none needs a new model.

| Feature | Design |
| --- | --- |
| Mentor cohort view | Anonymised batch upload and the most common gaps. Needs the privacy rules settled first: what an instructor may see about a named student, and what a student sees about the cohort. Accounts and ownership now exist, but a cohort view is a different question from "whose result is this". |
| Scanned-PDF OCR | A scanned PDF still returns `no_text_layer`. OCR would need a system binary (tesseract) that this machine does not have, and it changes what "the resume text" means for the privacy rules. |
| Native app, if wanted | The FastAPI backend serves a Flutter or React Native client unchanged. |

## Still needs people

* **Usability study:** six to eight peers, the 10-item System Usability Scale plus "what would you
  do next?", written up with a few anonymised comments.
* **Final report, slides and a recorded demo.**

## Smaller improvements noticed while building

* A semantic-tier threshold per skill category, or a calibration step, rather than one global value.
* Section-aware parsing so a keyword in a hobby line is not counted the same as one in experience.
* A negation cue placed after the skill ("Docker: none") is not detected.
* A longer multi-word skill name can shadow a shorter overlapping one; a catalog check for the
  common cases would catch these when the taxonomy grows.
* Switch the API tests from the deprecated Starlette `TestClient` + `httpx` pairing to the newer one
  when the pinned FastAPI supports it (the test run prints a deprecation warning).
