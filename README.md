# NEXUS LABS

[![CI](https://github.com/kartik1510/NEXUS-LABS/actions/workflows/ci.yml/badge.svg)](https://github.com/kartik1510/NEXUS-LABS/actions/workflows/ci.yml)

A local-first, explainable resume-to-role skill-gap tool. Upload a resume (PDF or DOCX), pick a
role, and get a **coverage** score where every skill points to the resume sentence that earned it,
plus free resources for the skills it could not find.

The score counts keywords. A small AI model then looks for skills described in other words and
marks them *uncertain*. Every result says what this cannot tell you: a missing keyword does not
prove a missing skill, and a present keyword does not prove proficiency. See
[`docs/ml_evaluation.md`](docs/ml_evaluation.md) for how accurate it is.

![A result page: 70% coverage, with matched, uncertain and potentially missing skills](docs/screenshots/results.png)

| Start here | Compare one resume with every role |
| --- | --- |
| ![Home page](docs/screenshots/home.png) | ![Analyze page with a ranked list of roles](docs/screenshots/compare-roles.png) |

## Built with

| Part | Tools |
| --- | --- |
| API | Python 3.11, FastAPI, SQLAlchemy, Alembic; SQLite locally, PostgreSQL 16 in Docker |
| Matching | Keyword and alias matcher, plus `BAAI/bge-small-en-v1.5` embeddings for paraphrased skills |
| Web app | Next.js 14, TypeScript, Tailwind CSS |
| Quality | pytest, Vitest, Playwright, Ruff, mypy, GitHub Actions |

## Quick start

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.11 for you) and Node 22 or newer.

```bash
git clone https://github.com/kartik1510/NEXUS-LABS.git
cd NEXUS-LABS
make install        # backend, frontend and the AI model (the model is about 130 MB, once)
make api            # terminal 1: API on http://127.0.0.1:8000 (SQLite, hot reload)
make web            # terminal 2: web app on http://127.0.0.1:3000
```

If port 3000 or 8000 is taken, pick others (and allow the web origin in the API):

```bash
API_PORT=8001 CORS_ORIGINS=http://127.0.0.1:3100 make api    # CORS_ORIGINS is read by the API
NEXT_PUBLIC_API_BASE=http://127.0.0.1:8001/api/v1 WEB_PORT=3100 make web
```

No resume handy? Upload one of the synthetic files in [`samples/`](samples/README.md); each one
demonstrates something different (a Word file, paraphrased skills, a weak resume). A PDF that is
only a picture of a resume cannot be read: there is no OCR.

### With Docker

```bash
docker compose up --build     # web on http://127.0.0.1:3000, API on http://127.0.0.1:8000
WEB_PORT=3100 docker compose up --build    # if 3000 is busy
```

The stack has been run end to end: the images build, PostgreSQL 16 comes up healthy, the API
migrates and seeds it, and a real analysis, a what-if, a role ranking, a PDF download and the
whole account flow were exercised against it. The containers are published on `127.0.0.1` only.

## Everyday commands

| Command | What it does |
| --- | --- |
| `make test` | Backend tests with coverage |
| `make lint` | Ruff, format check and strict mypy |
| `make eval` | Runs the labelled fixtures; fails on any regression; prints precision, recall, F1 |
| `make test-web` | Frontend tests (Vitest + Testing Library) |
| `make lint-web` | ESLint and `tsc --noEmit` |
| `make build-web` | Production build |
| `make check` | All of the above |
| `cd frontend && npm run gen:api` | Regenerate the frontend's types from the API's OpenAPI document |

## Try the API

```bash
curl http://127.0.0.1:8000/api/v1/jobs
curl -F resume=@my-resume.pdf -F job_id=junior-backend-engineer http://127.0.0.1:8000/api/v1/analyses
```

Interactive docs: `http://127.0.0.1:8000/api/v1/docs`. Every error is `{"code", "message"}`.

## How it works

Five pure stages in `backend/app/ml`: parse the resume, extract skills (aliases, longest match,
negation cues), score and classify, find skills described in other words (the semantic tier), and
recommend resources.
Only the evidence snippets (at most 240 characters each) are stored, and they expire after
`RESUME_TTL_HOURS` (default 24). Details: [`docs/architecture.md`](docs/architecture.md).

On top of that the result carries four extras, all derived from the same evidence:

- **What if I had one of these?** — the score if one more skill were matched, from the server.
- **Roadmap** — the gaps in the order to learn them, with an unmet prerequisite first (SQL before
  PostgreSQL).
- **Resume tips** — five rule-based checks on the resume itself. They need the text, so they are
  only on the result that was just created.
- **Coverage by category** — the same weighted coverage, split by the kind of skill.

`POST /analyses/rank-roles` scores one resume against every curated role, and `GET
/analyses/{id}/pdf` turns a result into a PDF to send to a mentor.

## Accounts (optional)

Accounts are **off by default**. With `ENABLE_AUTH=false` the app behaves exactly as it always
has: anyone with a result id can read that result until it expires.

With `ENABLE_AUTH=true`:

- a result belongs to the person who made it; another person's result answers `not_found`, so ids
  cannot be probed;
- `GET /analyses` is the caller's own history;
- passwords are stored only as a salted PBKDF2-HMAC-SHA256 hash (from the standard library, no
  extra dependency) and sessions as the SHA-256 of an opaque token.

```bash
ENABLE_AUTH=true make api    # sign in at http://127.0.0.1:3000/sign-in
```

Turning accounts on makes results made before it *unowned*, and an unowned result is not readable
by anyone. Delete them or turn the flag off again.

## Privacy and security

Everything binds to `127.0.0.1`. Raw resume text is never stored or logged. Read
[`docs/threat_model.md`](docs/threat_model.md), especially the **known Next.js 14 advisories** and
the pre-exposure checklist, before making the app reachable by anyone else. Use synthetic or
consented resumes only.

## Repository layout

```
backend/    FastAPI service: app/{api,schemas,services,ml,parsing,db,core}, alembic, scripts, tests
frontend/   Next.js 14 app (App Router, TypeScript strict, Tailwind), Vitest tests
data/       skills.json, jobs.json, resources.json, eval/ (labelled fixtures)
docs/       requirements, architecture, threat model, ML evaluation, decisions, the plans
e2e/        Playwright end-to-end tests
```

## Status

Built from [`docs/nexuslabs-implementation-plan.pdf`](docs/nexuslabs-implementation-plan.pdf)
following [`docs/superpowers/plans/2026-11-23-nexuslabs.md`](docs/superpowers/plans/2026-11-23-nexuslabs.md).

| Phase | State |
| --- | --- |
| A: foundation (upload, keyword matcher, API, three screens, Docker, CI) | Built and verified |
| B: pasted job descriptions, reload by link, delete, 6 roles, 175 skills, 85 verified resources, 30 labelled cases | Built and verified |
| B extras (what-if, best-fit roles, roadmap, resume tips, category chart) | Built and verified |
| C: semantic "uncertain" tier (runs on every analysis) and keyword-versus-hybrid evaluation | Built and evaluated; result is promising but not statistically distinguishable on 10 test cases |
| D: PDF export, accounts with per-user history (`ENABLE_AUTH=true`) | Built and verified; accounts are off by default (`ENABLE_AUTH=true` turns them on), the PDF download is always available |
| D: usability study, mentor cohort view, demo | Not started |

What has been verified here: backend tests (95% line and branch coverage; the parser worker's own code runs in a child process that coverage does not follow), frontend tests, a real-browser end-to-end
suite (including WCAG 2.2 AA scans) against the production build, strict type-checking, Bandit,
pip-audit and Semgrep (all clean), and the Docker Compose stack run end to end against PostgreSQL
16. What has **not** been run here: the usability study and the demo, which need people. Known
risks, including the Next.js 14 advisories, are in
[`docs/threat_model.md`](docs/threat_model.md).

### The semantic tier

Every analysis runs it: the keyword matcher first, then an embedding model
(`BAAI/bge-small-en-v1.5`) over the skills the keywords did not find. It adds "uncertain" skills and
a labelled potential score, and never changes the headline coverage. `make install` (or the Docker
build) downloads the model once; after that it runs offline. To fetch it on its own:

```bash
cd backend && uv run python -m scripts.download_model
```

If the model cannot load, every analysis returns `503 model_unavailable`: the app never silently
falls back to keyword-only results.
