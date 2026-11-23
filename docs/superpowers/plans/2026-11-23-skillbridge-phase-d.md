# SkillBridge AI — Phase D plan (buildable items)

> Continuation of [`2026-11-23-skillbridge-ai.md`](2026-11-23-skillbridge-ai.md). Phases A, B
> (core) and C are built and verified; Task 16 (the five Phase B extras) and the buildable parts
> of Phase D are the remaining work. Items that need people (a usability study with 6–8 peers,
> slides, a recorded demo, faculty deadlines) are **not** in this plan and stay in
> [`docs/roadmap-phase-d.md`](../../roadmap-phase-d.md).

**Goal:** finish the actionable extras, let a user take a result away as a PDF, and add optional
accounts so a result belongs to the person who made it.

**Architecture:** unchanged. New code lives in the same layers as the rest of the app (`api`,
`schemas`, `services`, `ml`, `db`, `core`), the `ml` package stays free of web and DB imports, and
every new endpoint lives under `/api/v1`.

**Tech Stack:** unchanged, plus `reportlab` promoted from the dev group to runtime dependencies
for the PDF export. No new framework, no new frontend library.

**Commits:** one commit at the end (the user asked for it). No automatic commits per task.

## Global constraints

- Same as the parent plan, plus:
  - **Auth is off by default.** `ENABLE_AUTH=false` keeps today's behaviour exactly: no accounts,
    no session, and any result id still reads the result. The flag only *adds* ownership.
  - **No new error codes in the nine domain codes.** Auth adds transport-level codes
    (`unauthorized`, `forbidden`, `conflict`) next to the existing `invalid_request`,
    `internal_error` and `not_ready`, following the pattern already in `app/core/errors.py`.
  - **Raw resume text is still never stored.** Auth adds a user id to a result; it never adds a
    resume column. Passwords are stored only as a salted PBKDF2-HMAC-SHA256 hash.
  - **A result never leaks its owner.** Reading someone else's result answers `not_found`, not
    `forbidden`, so ids cannot be probed.
  - The PDF export contains only what the API already returns: the score, the per-skill evidence
    snippets and the resource links.

---

## Task 16: Actionable extras on the explainable pipeline

**Files:**
- Create: `backend/app/ml/{whatif,roadmap,tips,categories}.py`,
  `backend/app/api/routes_extras.py` (or extend `routes_analyses.py`),
  `backend/app/schemas/extras.py`,
  `backend/tests/unit/test_{whatif,roadmap,tips,categories}.py`,
  `backend/tests/api/test_extras.py`
- Create: `frontend/src/components/{WhatIf,Roadmap,ResumeTips,CategoryRadar,RoleRanking}.tsx`
- Test: `frontend/src/tests/extras.test.tsx`

**Interfaces:**
- Produces (pure functions in `app/ml`):
  ```python
  @dataclass(frozen=True) class WhatIf:
      added_skill_id: str; before: float; after: float; delta: float
  def what_if(results: Sequence[SkillResult], add: str) -> WhatIf
  #   before = the stored keyword score; after = the same score with `add` treated as matched.
  #   An already-matched skill and a skill the role does not ask for both give delta 0.

  @dataclass(frozen=True) class RoadmapStep:
      skill_id: str; name: str; weight: float; required: bool
  def build_roadmap(results: Sequence[SkillResult], catalog: Catalog) -> list[RoadmapStep]
  #   Gaps (potentially_missing) by weight descending; an unmet prerequisite is inserted
  #   before its dependent (SQL before PostgreSQL); each skill appears once.

  @dataclass(frozen=True) class Tip:
      code: str; message: str
  def resume_tips(text: str) -> list[Tip]
  #   Five rules: no skills heading, no digits in bullets, under 150 words, over 1200 words,
  #   no contact pattern.

  def category_coverage(results: Sequence[SkillResult], catalog: Catalog) -> dict[str, float]
  #   Weighted coverage per skill category, 0..100.
  ```
- Produces (API):
  - `GET /analyses/{id}/what-if?add=<skill_id>` → `{added_skill_id, before, after, delta}`;
    `not_found` for an unknown analysis or an unknown skill id.
  - `POST /analyses/rank-roles` (multipart `resume` only) → `[{job_id, title, score}]`, score
    descending, ties by title. Nothing is stored: it is a preview, not a result.
  - `AnalysisOut` gains `roadmap` and `category_coverage`. `tips` is returned by
    `POST /analyses` only, because tips need the resume text, which is never stored;
    `GET /analyses/{id}` omits the field.
- UI: a "Roadmap" and "Resume tips" tab pair and an SVG category radar on the result page; a
  "What if I add…" picker on the gap list; a ranked list of roles on the analyze page.

**Design notes:**
- `roadmap` and `category_coverage` are computed from the **stored evidence rows**, not from the
  role, so they also work for a pasted job description (which has no row in `jobs`).
- A prerequisite counts as met only when its status is `matched`; `uncertain` means "confirm it
  first", so it still earns a step.
- The radar is hand-drawn SVG: no chart library, matching the plan's rule for the rest of the UI.

- [ ] **Step 1:** Write the failing unit tests for the four `ml` functions: what-if delta on a
  hand-computed score (adding `docker`, weight 0.08, to 60.0 gives 68.0); delta 0 for an
  already-matched and for a non-required skill; roadmap puts `sql` before `postgresql`, never
  repeats a skill, and orders gaps by weight; tips fire exactly on crafted resumes and stay
  silent on a good one; category coverage sums correctly over the categories the role asks for.
- [ ] **Step 2:** Run, expect FAIL.
- [ ] **Step 3:** Implement the four modules. They take `SkillResult` lists and a `Catalog` and
  do no I/O.
- [ ] **Step 4:** Run, expect PASS.
- [ ] **Step 5:** Write the failing API tests: `what-if` on a stored analysis, `not_found` for an
  unknown analysis and an unknown skill, `rank-roles` ordering and tie rule, `roadmap` and
  `category_coverage` present in `POST` and `GET`, `tips` present in `POST` and absent from `GET`.
- [ ] **Step 6:** Run, expect FAIL. **Step 7:** Implement the schemas, the service wiring and the
  routes. **Step 8:** Run, expect PASS.
- [ ] **Step 9:** Write the failing frontend tests: the tab pair switches panels, the radar
  renders one polygon per category, the what-if picker calls the API and shows the new score, the
  role list is ordered as the API returned it.
- [ ] **Step 10:** Run, expect FAIL. **Step 11:** Implement the components and the API client
  calls. **Step 12:** Run, expect PASS.

---

## Task 23: PDF export of a result

**Files:**
- Create: `backend/app/services/pdf_export.py`, `backend/tests/unit/test_pdf_export.py`
- Modify: `backend/pyproject.toml` (move `reportlab` into the runtime dependencies),
  `backend/app/api/routes_analyses.py`
- Modify: `frontend/src/components/ResultsView.tsx` (a "Download PDF" link)
- Test: `backend/tests/api/test_pdf_export.py`

**Interfaces:**
- Produces: `GET /analyses/{id}/pdf` → `application/pdf`, `Content-Disposition: attachment`.
  It returns the same `{code, message}` error body as every other endpoint when the analysis is
  unknown or expired.
- Produces: `build_pdf(analysis: AnalysisOut) -> bytes` — a pure function over the response
  model, so it can be tested without a database.

**Design notes:**
- The PDF carries the score, the formula in one line, the three skill columns with their
  evidence snippets, the gaps and the resource links. It carries nothing else: no file name, no
  raw resume text, no user id.
- The response is `no-store`, like every other analysis response.

- [ ] **Step 1:** Write the failing tests: the bytes start with `%PDF-`, the text mentions the job
  title and the score, a missing skill appears in the output, and an unknown analysis id answers
  `not_found` with the standard body.
- [ ] **Step 2:** Run, expect FAIL.
- [ ] **Step 3:** Implement `build_pdf` with reportlab (platypus: title, paragraphs, tables) and
  the route. Move `reportlab` to the runtime dependencies and re-lock.
- [ ] **Step 4:** Run, expect PASS; `uv run pytest` green.

---

## Task 24: Accounts, ownership and history (behind a feature flag)

**Files:**
- Create: `backend/app/services/auth_service.py`, `backend/app/api/routes_auth.py`,
  `backend/app/db/models.py` (`users`, `sessions`), `backend/app/db/repositories.py`,
  `backend/alembic/versions/0002_users_and_sessions.py`,
  `backend/tests/unit/test_auth_service.py`, `backend/tests/api/test_auth.py`
- Modify: `backend/app/core/config.py`, `backend/app/core/errors.py`, `backend/app/main.py`,
  `backend/app/api/deps.py`, `backend/app/services/analysis_service.py`,
  `backend/app/api/routes_analyses.py`, `.env.example`
- Create: `frontend/src/lib/auth.ts`, `frontend/src/app/sign-in/page.tsx`,
  `frontend/src/app/history/page.tsx`, `frontend/src/components/AuthNav.tsx`
- Test: `frontend/src/tests/auth.test.tsx`

**Interfaces:**
- Produces (settings): `enable_auth: bool = False`, `session_ttl_hours: int = 24`,
  `password_iterations: int = 600_000`.
- Produces (tables): `users` (id, username unique, password_hash, created_at), `sessions`
  (token_hash primary key, user_id, created_at, expires_at), and `analyses.user_id` (nullable,
  `ON DELETE CASCADE`).
- Produces (API, mounted only when `enable_auth` is true):
  - `POST /auth/register` `{username, password}` → `201 {username, token}`
  - `POST /auth/login` `{username, password}` → `200 {username, token}`
  - `POST /auth/logout` (Bearer) → `204`
  - `GET /auth/me` (Bearer) → `{username}`
  - `GET /auth/status` (always mounted) → `{enabled: bool}`
- Produces (API, when `enable_auth` is true):
  - `POST /analyses` needs a session (`unauthorized` without one) and stores the owner.
  - `GET /analyses/{id}`, `DELETE /analyses/{id}` and `GET /analyses/{id}/what-if` answer
    `not_found` for a result owned by somebody else.
  - `GET /analyses` → the caller's own history, newest first.

**Design notes:**
- Passwords are hashed with PBKDF2-HMAC-SHA256 from the standard library (`hashlib`), so the app
  gains no password-hashing dependency. The stored format is
  `pbkdf2_sha256$<iterations>$<salt>$<hash>`; the salt is 16 random bytes per user.
- Sessions are opaque random tokens (`secrets.token_urlsafe(32)`). Only the SHA-256 of the token is
  stored, so a database copy does not hand out live sessions. The token travels in the
  `Authorization: Bearer` header.
- Ownership is checked on every read, write and delete of a result; the check happens in the
  service, not in the route, so no route can forget it.
- The frontend keeps the token in `localStorage`, sends it on every API call, and hides the
  account UI when `GET /auth/status` says auth is off.

- [ ] **Step 1:** Write the failing unit tests for the auth service: a password is stored only as
  a hash, the hash verifies the right password and rejects a wrong one, a session token verifies
  and expires, a deleted user takes their sessions with them.
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement the service. **Step 4:** Run, expect PASS.
- [ ] **Step 5:** Write the failing API tests: register → login → analyse → read; a second user
  cannot read the first user's result (`not_found`); `GET /analyses` lists only the caller's
  history; without a session `POST /analyses` answers `unauthorized`; with `enable_auth` off the
  old behaviour is unchanged and `/auth/status` says `enabled: false`.
- [ ] **Step 6:** Run, expect FAIL.
- [ ] **Step 7:** Implement the models, the migration, the repository methods, the routes, the
  ownership checks and the feature flag.
- [ ] **Step 8:** Run, expect PASS; the migration test still matches the models.
- [ ] **Step 9:** Write the failing frontend tests: the API client sends the bearer token, the
  sign-in page registers and signs in, the history page lists the analyses, and the account UI is
  hidden when auth is off.
- [ ] **Step 10:** Run, expect FAIL. **Step 11:** Implement the frontend. **Step 12:** Run, expect PASS.

---

## Task 25: Documentation and the release gate

**Files:**
- Modify: `README.md` (status table, new commands), `docs/roadmap-phase-d.md` (what is now built),
  `docs/architecture.md` (the new endpoints and tables), `docs/threat_model.md` (the accounts
  section, the PDF export, and what the flag does not protect).

- [ ] **Step 1:** Update the four documents. Every claim in the README's status table must match
  what the code does; the PDF export and the accounts are described as *off by default*.
- [ ] **Step 2:** Run the full gate: `make lint`, `make test`, `make eval`, `make lint-web`,
  `make test-web`, `make build-web`, and the Playwright suite against the production build.
- [ ] **Step 3:** Re-run the security sweep (`bandit -r backend/app`, `pip-audit`, `npm audit
  --omit=dev`) and triage what it finds.
- [ ] **Step 4:** Report honestly: what passed, what could not be run here (the Docker daemon),
  and what still needs people.
