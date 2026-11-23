# Architecture

SkillBridge is a local-first, explainable resume-to-role skill-gap tool. Every number on screen
traces to a function in `backend/app/ml` and to a sentence in the resume.

```
Browser (Next.js 14, installable PWA)
   |  typed client generated from the API's OpenAPI document
   v
FastAPI service  /api/v1
   api -> schemas -> services -> ml / parsing -> db -> core
   |
   +-- ml pipeline (pure functions)
   |     1 parse_resume   PDF/DOCX bytes to text, with upload guards
   |     2 extract_skills normalise, longest-match aliases, negation cues
   |     3 score+classify weighted coverage, three statuses per skill
   |     4 semantic tier  (Phase C, MATCHER_MODE=hybrid)
   |     5 recommend      top 5 resources by gap weight covered
   |
   +-- derived from the same evidence (Phase B extras and D)
   |     roadmap         gaps in learning order, prerequisites first
   |     category chart  weighted coverage per skill category
   |     what-if         the score with one more skill matched
   |     tips            rule-based checks on the resume text (upload only)
   |     PDF             the result as a document to share
   v
PostgreSQL 16 (SQLite in tests and quick local runs): analyses + evidence snippets only
Curated data: data/skills.json, jobs.json, resources.json
```

## Layers

Each backend layer has one folder, in the order a request travels. `ml` has no web or database
imports, so each stage is a pure function that can be tested alone.

| Layer | Responsibility |
| --- | --- |
| `app/api` | HTTP routes only, plus ASGI middleware (body-size limit, safe 500s) |
| `app/schemas` | Pydantic request and response models; the source of the frontend's types |
| `app/services` | Orchestrates parse, ml, store; the only layer that touches both `ml` and `db` |
| `app/ml` | Catalog loading, normalisation, extraction, scoring, classification, recommendation |
| `app/parsing` | Resume bytes to text with magic-byte, size, page and zip-bomb guards |
| `app/db` | SQLAlchemy 2 models, repositories, seeding, sessions |
| `app/core` | Settings, error codes, privacy-safe logging |

## Endpoints

| Endpoint | What it does |
| --- | --- |
| `GET /health`, `GET /ready` | Liveness, and readiness (database, curated data, model) |
| `GET /jobs`, `GET /jobs/{id}`, `GET /skills` | The curated roles and taxonomy |
| `POST /analyses` | Analyse a resume for a role id or a pasted job description |
| `GET /analyses` | The caller's own history (accounts on; `unauthorized` otherwise) |
| `GET /analyses/{id}` | One result, by the id from the upload |
| `DELETE /analyses/{id}` | Delete a result and its evidence |
| `GET /analyses/{id}/what-if?add=` | The score if one more skill were matched |
| `GET /analyses/{id}/pdf` | The result as a PDF, to send to a mentor |
| `POST /analyses/rank-roles` | One resume against every role, best first; nothing is stored |
| `GET /auth/status` | Whether this app has accounts (always available) |
| `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` | Accounts |

## Derived results

The roadmap, the category chart and the what-if simulator are all computed from the **stored
evidence rows**, not from the role. Two consequences: they are identical on the response that
created the analysis and on a later reload of it, and they work for a pasted job description,
which has no row in the curated `jobs` table.

The resume tips are the exception: they need the resume text, which is never stored, so they are
computed while the resume is in hand and returned with that one response. A later reload has no
tips to show, and says so.

## Accounts (optional)

`ENABLE_AUTH` is false by default, and then the app has no accounts at all: a result is readable
by anyone who has its id, exactly as before. With it true:

- `app/services/auth_service.py` owns users and sessions. Passwords are hashed with
  PBKDF2-HMAC-SHA256 from the standard library (`hashlib`), so no password-hashing dependency is
  added. A stored hash is `pbkdf2_sha256$<iterations>$<salt>$<hash>`.
- A session token is 32 random bytes from `secrets`. Only its SHA-256 is stored, so a copy of the
  database does not hand out live sessions. The token travels in the `Authorization: Bearer`
  header, never in a URL.
- `analyses.user_id` records the owner. The ownership check lives in the service, not in the
  route, so no route can forget it; somebody else's result answers `not_found`, not `forbidden`,
  so ids cannot be probed.

## Semantic tier (hybrid mode)

`MATCHER_MODE=hybrid` adds stage 4. `app/ml/semantic.py` splits the resume into sentences and
bullets of at most 64 words, embeds them with `BAAI/bge-small-en-v1.5`, and for every required skill
the keyword tier missed takes the closest sentence; at or above `SEMANTIC_THRESHOLD` (0.72, chosen
on the dev split) the skill becomes `uncertain` with that sentence and its similarity as evidence.
Sentences containing a negation cue are never used. Skill vectors are cached per model in
`data/cache/`. `app/services/semantic_tier.py` loads the model in the background at startup and
reports it on `/ready`; if it cannot load, analyses return `503 model_unavailable`. The semantic
packages are an optional install (`uv sync --extra semantic`); keyword mode never imports them.

## Key decisions

* **Offsets and evidence.** Normalisation keeps case and newlines; matching is case-insensitive
  except for taxonomy entries marked `case_sensitive` (words such as `Express` or `Flask`). A hit
  stores the sentence it came from, hard-capped at 240 characters, and the match offsets *within
  that snippet*, so the UI can highlight without ever receiving the resume.
* **Honest statuses.** `matched`, `uncertain` (hybrid mode only) and `potentially_missing`. The UI
  states on every result that a missing keyword does not prove a missing skill and a present one
  does not prove proficiency.
* **One contract.** The frontend's TypeScript types are generated from the backend's OpenAPI
  document (`npm run gen:api`); CI fails if the committed types are stale.
* **Errors.** Nine domain codes (`unsupported_format`, `file_too_large`, `too_many_pages`,
  `no_text_layer`, `corrupt_file`, `unknown_job`, `model_unavailable`, `not_found`, `expired`) and
  seven transport codes (`invalid_request`, `internal_error`, `not_ready`, `unauthorized`,
  `forbidden`, `conflict`, `too_many_attempts`). Every body is `{code, message}`.
* **Untrusted files are parsed in a worker process.** `parse_resume` is a pure function, but the
  API calls it through `ParserSandbox` (`app/parsing/sandbox.py`): one `spawn`ed worker with an
  address-space limit and a deadline, killed and replaced when a file misbehaves, answering in
  JSON. Files are parsed one at a time. The worker starts with the first upload, so keyword-only
  startup and the tests that never upload stay as fast as before.
* **The PDF carries nothing more than the API does.** `build_pdf` is a pure function over the
  response model, so the document cannot contain anything the result did not already hold: no
  file name, no raw resume text, no user id.

## Data provenance

`data/skills.json`, `jobs.json` and `resources.json` are authored by hand for this project.
ESCO and O\*NET were *not* copied (their licences need reading first); extending the taxonomy
from them is a future option and each source must be credited here when used.

Learning resources are free or openly accessible pages. Each link was requested over HTTPS on the
date in its `last_verified_at` field and answered with a success status; re-check before a demo
with `backend/scripts/check_links.py` (Phase B).

## Design notes (frontend)

The memorable element is a highlighter mark on resume text, because the product's idea is that
every score points at a sentence. Colour is ink navy on cool paper, with highlighter yellow used
only for evidence. Type is Newsreader for anything that is or quotes the resume and Public Sans
for controls, both self-hosted through `@fontsource-variable` packages (no font requests at
runtime). Confidence is encoded by border style as well as colour and label: solid for matched,
dashed for uncertain, dotted for potentially missing.
