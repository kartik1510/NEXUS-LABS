# SkillBridge AI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (chosen: native, single session) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build SkillBridge, a local-first, explainable resume-to-role skill-gap web app (installable PWA) with a keyword baseline (Phase A), a usable product (Phase B), an embedding "uncertain" tier with a head-to-head evaluation (Phase C), and an audited, verified result.

**Architecture:** Next.js 14 frontend talks to a FastAPI service under `/api/v1`. The service runs five pure pipeline stages in `app/ml` (parse, extract, score+classify, semantic tier, recommend) over curated JSON in `data/`, and stores only evidence snippets in PostgreSQL 16 (SQLite in tests). Layers inside the backend, in request order: `api`, `schemas`, `services`, `ml`, `parsing`, `db`, `core`. `ml` has no web or DB imports.

**Tech Stack:** Python 3.11 (uv), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, pdfplumber, python-docx, sentence-transformers (Phase C), pytest, ruff, mypy strict; Next.js 14 App Router, TypeScript strict, Tailwind, Vitest + Testing Library, Playwright; Docker Compose; GitHub Actions.

**Spec:** `docs/skillbridge-implementation-plan.pdf` (copy of "SkillBridge AI — Full Implementation Plan", 2026-11-23). Section numbers below (§) refer to it.

**Scope of this plan:** Phases A, B and C in full, then an audit task. Phase D items that need people or a deployment target (usability study with 6-8 peers, report, slides, recorded demo, auth + history, PDF export, mentor cohort view) are out of this plan and listed in Task 22 as documented follow-ups.

**Commits:** Not made automatically (the user has not asked for them). Each task ends with a verification checkpoint instead of a commit step. `git init` is done so diffs can be reviewed.

## Global Constraints

Every task's requirements include this section. Values are copied from the spec.

- Python 3.11; FastAPI; Pydantic v2; SQLAlchemy 2; Alembic. Next.js 14 App Router; TypeScript strict; Tailwind. PostgreSQL 16 via Compose; SQLite for tests.
- Parsing: pdfplumber for PDF, python-docx for DOCX. Magic bytes: `%PDF-` for PDF; a ZIP containing `word/document.xml` for DOCX. Max size 10 MB; max 40 pages. The uploaded filename is never used for any file operation.
- Keyword matcher is the default (`MATCHER_MODE=keyword`); `MATCHER_MODE=hybrid` switches the semantic tier on. Embedding model `BAAI/bge-small-en-v1.5` (fallback `all-MiniLM-L6-v2`). If the model cannot load, return `503 model_unavailable`; never fall back silently.
- Score `S = 100 * sum(w_i * m_i) / sum(w_i)`, `m_i` in {0, 1}, clamped to 0-100. The scorer rejects negative, non-finite and zero-sum weights. Role weights must sum to 1.0 or the loader rejects the file.
- Extractor: normalise with Unicode NFKC, unify hyphens and slashes; one regex per skill built from name plus aliases with word boundaries that still allow `C++`, `C#`, `Node.js`, `scikit-learn`; ignore one-character surface forms; take the longest non-overlapping match (`JavaScript` beats `Java`); drop a match if a negation cue (`no`, `not`, `without`, `lack`, `never`) appears within 6 tokens before it in the same sentence; return one hit per skill with its sentence and character offsets.
- Statuses: `matched` (alias or name found and not negated), `uncertain` (no keyword hit, semantic similarity at or above threshold, hybrid only), `potentially_missing` (everything else).
- Output per skill: `skill_id`, `status`, `weight`, `evidence` = `{snippet, start, end, method (keyword|semantic), similarity (semantic only)}`. The UI renders this and nothing else; no number appears without evidence.
- Semantic tier: lazy model load; embed each skill once as "name, aliases, short description" and cache vectors in `data/cache/`; split resume into sentences/bullets of at most 64 tokens; for each skill without a keyword hit take the highest cosine over resume chunks; at or above threshold the skill is `uncertain` with chunk and similarity as evidence. Threshold is swept on the dev split only and reported on the held-out test split. Two numbers: keyword score and "potential score" (uncertain counted at half weight), the second labelled as an estimate.
- Recommender: rank resources by total weight of the gap skills they cover; ties broken by title; return the top 5.
- API under `/api/v1`: `GET /health`, `GET /ready` (DB and data files), `GET /jobs`, `GET /jobs/{id}`, `POST /analyses` (multipart `resume` + `job_id`, or `job_text` in Phase B), `GET /analyses/{id}` (UUIDv4), `DELETE /analyses/{id}`, `GET /skills`. Phase B extras: `GET /analyses/{id}/what-if?add=<skill_id>`, `POST /analyses/rank-roles`, a `roadmap` field in the analysis result.
- Error codes, exactly: `unsupported_format`, `file_too_large`, `too_many_pages`, `no_text_layer`, `corrupt_file`, `unknown_job`, `model_unavailable` (503), `not_found`, `expired`. Every error body is `{code, message}` and contains no resume text. A scanned PDF with no text layer returns `no_text_layer`, never a 500.
- Database tables: `jobs`, `skills`, `resources` (seeded from JSON), `analyses` (id, job_id, score, potential_score, matcher_mode, parser_version, taxonomy_version, created_at, expires_at), `analysis_skill_evidence` (analysis_id, skill_id, status, weight, snippet, start, end, method, similarity). Raw resume text is never stored; only snippets that back a result. Results expire after `RESUME_TTL_HOURS`; a cleanup job deletes expired rows.
- Logging: a filter drops `resume` and `payload` keys; a test fails if resume text reaches the logs.
- Security: bind every service to `127.0.0.1`; containers run as a non-root user; validate magic bytes, size and page count before parsing; use synthetic or consented resumes only in tests and demos. No authentication until Phase D.
- Resources: URL must be `https://` with a real hostname (reject `javascript:`, `data:`, `file:`); each entry lists `skills`, `level`, `type` (course, docs, video, book) and `last_verified_at`; only free or openly accessible resources, verified before adding.
- UI wording: call the number "coverage", never "match probability"; show the formula in a collapsible panel; group skills in three columns (Matched, Uncertain, Potentially missing) with weight and the highlighted resume sentence on each card; show both disclaimers on every result ("a missing keyword does not prove a missing skill", "a present keyword does not prove proficiency"); sort gaps by weight; map every error code to a plain-language message (`no_text_layer` becomes "This PDF looks scanned; export a text version"); loading, empty and error states; keyboard-accessible controls; readable contrast.
- Evaluation honesty: report accuracy numbers only with at least 30 labelled cases; until then the report says "preliminary prototype evaluation". Labels written by one author (this build) are single-annotator, so no Cohen's kappa is claimed; `docs/ml_evaluation.md` states this plainly. Report the hybrid-vs-keyword result even if hybrid does not help.
- Non-goals: job-board scraping, paid inference APIs, Redis/Celery/Kubernetes, hiring-outcome claims, generative explanations.

## Decisions made while planning (the builder's calls, not the spec's)

1. **Offsets and case.** Normalisation preserves case and newlines; regexes use `re.IGNORECASE`, so offsets index the normalised text and snippets keep readable casing. Taxonomy entries may set `"case_sensitive": true` for words that are also English (`Go`, `R`, `Spark`, `Express`); those match without `IGNORECASE`.
2. **Bounded snippets.** A snippet is the sentence containing the hit, hard-capped at 240 characters centred on the match, so a punctuation-free resume cannot make us store the whole text.
3. **Data file shapes.** `skills.json` = `{"version": str, "skills": [...]}`; `jobs.json` = `{"jobs": [...]}`; `resources.json` = `{"resources": [...]}`. `taxonomy_version` in the DB is the `version` string.
4. **Catalog loader location.** `app/ml/catalog.py` (not in the spec's tree) holds the dataclasses and `load_catalog`; it does file reads only, no web or DB imports.
5. **HTTP status map.** `unsupported_format` 415, `file_too_large` 413, `too_many_pages` 422, `no_text_layer` 422, `corrupt_file` 422, `unknown_job` 404, `not_found` 404, `expired` 410, `model_unavailable` 503.
6. **Ports.** Compose uses `${API_PORT:-8000}` and `${WEB_PORT:-3000}`, both published on `127.0.0.1`. Port 3000 is occupied on this machine, so local runs here use `WEB_PORT=3100`.
7. **Docker is not running on this machine.** Compose files are validated with `docker compose config` and Dockerfile linting only; `docker compose up` is listed as unverified in the final report unless the daemon becomes available.
8. **Fixtures.** Eval fixtures are plain-text resumes plus a labels JSON under `data/eval/`; PDF/DOCX parser tests build their files in code (reportlab, python-docx) so no binaries are committed. About a third of the fixtures are hand-written paraphrase cases (no literal skill word) so the semantic tier has something to find.
9. **Taxonomy and resources are authored, not copied.** ESCO/O*NET are not copied (licence risk); taxonomy entries are written by hand and sources are credited in `docs/`. Resource links are checked by HTTP and `last_verified_at` is set only for links that returned 2xx on 2026-11-23.

## Review Focus

Inputs the spec implies but no feature task would otherwise test. Each line has a pinned test in the task that owns the code.

1. **Punctuation-free resume** (bullets with no full stops, or one giant line): the snippet must stay at or under 240 characters and still contain the match. Pinned in Task 3.
2. **Zip-bomb DOCX** (tiny file that inflates enormously) and a DOCX-named PDF or vice versa: refuse with `file_too_large` or `corrupt_file`, never exhaust memory. Pinned in Task 5.
3. **English-word skill names** (`Go`, `R`, `Spark`, `Express`) must not match in "go to market", "R&D", "sparkling", "express interest". Pinned in Task 3.
4. **Empty, whitespace-only or non-skill resume** returns score 0 with every skill `potentially_missing`, not a 500 and not a division by zero. Pinned in Tasks 4 and 8.
5. **Hostile or odd text**: NUL bytes, full-width or look-alike characters, non-breaking hyphens in `scikit-learn`, and filenames such as `../../etc/passwd` or with NULs. Normalisation handles them; the filename is ignored. Pinned in Tasks 3 and 5.

---

## Phase A: Foundation (gate: 12 fixtures pass, `make test` and `make eval` green, CI file valid, UI works end to end)

### Task 1: Repository scaffold and quality tooling

**Files:**
- Create: `backend/pyproject.toml`, `backend/app/__init__.py` (and `__init__.py` in each package dir), `backend/tests/{unit,api,eval}/__init__.py`, `backend/tests/conftest.py`, `Makefile`, `.gitignore`, `.env.example`, `README.md` (stub)
- Test: `backend/tests/unit/test_smoke.py`

**Interfaces:**
- Produces: `make test` (backend pytest), `make lint` (ruff check, ruff format --check, mypy strict), `make eval`, `make api`, `make web`, `make up`; `Settings` is added in Task 6, not here.

- [ ] **Step 1:** `cd backend && uv init`-style layout with `requires-python = ">=3.11,<3.13"`, `uv python pin 3.11`, dev group: pytest, pytest-cov, httpx, ruff, mypy, bandit, pip-audit, reportlab. Runtime: fastapi, uvicorn, pydantic, pydantic-settings, sqlalchemy, alembic, psycopg[binary], pdfplumber, python-docx, python-multipart.
- [ ] **Step 2:** Write `tests/unit/test_smoke.py::test_import_app` asserting `import app` works; run `uv run pytest -q`, expect PASS.
- [ ] **Step 3:** Configure ruff (line length 100, rules E,F,I,B,UP,S for non-test code), mypy `strict = true`, pytest `--cov=app --cov-report=term-missing`. Run `make lint test`, expect green.

### Task 2: Curated data and catalog loader

**Files:**
- Create: `data/skills.json` (44 skills, 6 categories: language, framework, data, devops, web, practices), `data/jobs.json` (3 roles: `junior-backend-engineer` with the spec's weights, `data-analyst`, `frontend-developer`), `data/resources.json` (11 entries covering the 44 skills' main gaps, including `ci-cd` and `agile`), `backend/app/ml/catalog.py`
- Test: `backend/tests/unit/test_catalog.py`

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True) class Skill: id: str; name: str; category: str; aliases: tuple[str, ...]; description: str; case_sensitive: bool = False; prerequisites: tuple[str, ...] = ()
  @dataclass(frozen=True) class JobSkill: skill_id: str; weight: float
  @dataclass(frozen=True) class Job: id: str; title: str; required: tuple[JobSkill, ...]
  @dataclass(frozen=True) class Resource: id: str; title: str; url: str; skills: tuple[str, ...]; level: str; type: str; last_verified_at: date
  @dataclass(frozen=True) class Catalog: skills: dict[str, Skill]; jobs: dict[str, Job]; resources: tuple[Resource, ...]; taxonomy_version: str
  class CatalogError(ValueError): ...
  def load_catalog(data_dir: Path) -> Catalog
  ```

- [ ] **Step 1: Write failing tests** in `test_catalog.py`: `test_real_data_loads` (3 jobs, 44 skills, every job weight sums to 1.0 within 1e-9, every job skill id exists in taxonomy); `test_rejects_weights_not_summing_to_one`; `test_rejects_unknown_skill_in_job`; `test_rejects_bad_resource_urls` parametrised over `javascript:alert(1)`, `data:text/html,x`, `file:///etc/passwd`, `http://example.com`, `https://` (no host); `test_rejects_resource_missing_fields`; `test_rejects_duplicate_ids`. Tests that need bad data write temp JSON under `tmp_path`.
- [ ] **Step 2:** Run `uv run pytest backend/tests/unit/test_catalog.py -q`, expect FAIL (module missing).
- [ ] **Step 3:** Write the three JSON files by hand (aliases per the spec example, e.g. `scikit-learn` aliases `sklearn`, `scikit learn`; no `Go` alias beyond `golang`). Implement `load_catalog` with strict validation raising `CatalogError`.
- [ ] **Step 4:** Run the file, expect PASS.

### Task 3: Normaliser and skill extractor

**Files:**
- Create: `backend/app/ml/normalize.py`, `backend/app/ml/extractor.py`
- Test: `backend/tests/unit/test_normalize.py`, `backend/tests/unit/test_extractor.py`

**Interfaces:**
- Consumes: `Skill` from Task 2.
- Produces:
  ```python
  def normalize(text: str) -> str   # NFKC; remove NUL/control chars except \n; map en/em/non-breaking/figure dashes and U+2011 to "-"; collapse runs of spaces/tabs; keep case and newlines
  def sentence_span(text: str, pos: int) -> tuple[int, int]   # span of the sentence/bullet containing pos; sentence breaks at . ! ? ; newline and bullet glyphs
  @dataclass(frozen=True) class SkillHit: skill_id: str; start: int; end: int; snippet: str; snippet_start: int
  class SkillMatcher:
      def __init__(self, skills: Iterable[Skill]) -> None
      def extract(self, text: str) -> dict[str, SkillHit]   # keyed by skill_id; text must already be normalised
  MAX_SNIPPET_CHARS = 240
  ```

- [ ] **Step 1: Write failing tests.** `test_normalize.py`: NFKC folds full-width `Ｐｙｔｈｏｎ` to `Python`; non-breaking hyphen in `scikit‑learn` becomes `scikit-learn`; NUL removed; newlines kept. `test_extractor.py`: `test_alias_match` (`sklearn` hits `scikit-learn`); `test_longest_match_wins` (`JavaScript` text hits javascript and not java); `test_special_names` (`C++`, `C#`, `Node.js` each hit exactly once); `test_one_hit_per_skill_with_offsets` (`text[hit.start:hit.end]` equals the surface form, first occurrence); `test_negation` table: `no experience with Docker`, `without Docker`, `never used Docker`, `lack Docker` give no Docker hit, while `no complaints. Used Docker daily` (cue in a different sentence) and a cue more than 6 tokens before the skill do not negate; `test_known_limitation_not_only_x_but_y` pins the spec's blunt rule (`not only Python but Docker` drops Docker, documented as a known false negative in `docs/ml_evaluation.md`); `test_single_character_forms_ignored` (skill with alias `r` is not matched by a bare `r`); `test_case_sensitive_words` (a test-local taxonomy with `Express` and `Spark` marked `case_sensitive`, `Spark` also aliased `apache spark`: "express interest in sparkling water" yields no hits, while "Built APIs with Express and Apache Spark" yields both); `test_bounded_snippet_without_punctuation` (a 5,000-character line with the skill in the middle gives `len(snippet) <= 240` and `skill surface in snippet`); `test_empty_and_whitespace` returns `{}`.
- [ ] **Step 2:** Run both files, expect FAIL.
- [ ] **Step 3:** Implement. One compiled pattern per skill: `(?<![\w+#.])(?:alt1|alt2|...)(?![\w+#])` built from `re.escape`d forms sorted longest first, with a trailing-dot allowance for `Node.js`-style names; collect candidate matches across all skills, sort by (start, -length), and greedily keep non-overlapping ones, then keep the first non-negated hit per skill. Negation: tokenise the text between the sentence start and the match start, look at the last 6 tokens for a cue.
- [ ] **Step 4:** Run both files, expect PASS.

### Task 4: Scorer, classifier and recommender

**Files:**
- Create: `backend/app/ml/scorer.py`, `backend/app/ml/classifier.py`, `backend/app/ml/resources.py`
- Test: `backend/tests/unit/test_scorer.py`, `test_classifier.py`, `test_resources.py`

**Interfaces:**
- Consumes: `Job`, `Resource` (Task 2), `SkillHit` (Task 3).
- Produces:
  ```python
  def validate_weights(weights: Mapping[str, float]) -> None            # ValueError on negative, NaN/inf, or sum == 0
  def coverage_score(weights: Mapping[str, float], matched: set[str]) -> float   # 0..100
  class Status(StrEnum): MATCHED="matched"; UNCERTAIN="uncertain"; POTENTIALLY_MISSING="potentially_missing"
  @dataclass(frozen=True) class Evidence: snippet: str; start: int; end: int; method: Literal["keyword","semantic"]; similarity: float | None
  @dataclass(frozen=True) class SkillResult: skill_id: str; status: Status; weight: float; evidence: Evidence | None
  def classify(job: Job, hits: Mapping[str, SkillHit], uncertain: Mapping[str, Evidence] | None = None) -> list[SkillResult]   # one result per job skill, job order
  def potential_score(results: Sequence[SkillResult]) -> float          # uncertain counted at 0.5
  @dataclass(frozen=True) class Recommendation: resource_id: str; covered_skill_ids: tuple[str, ...]; gap_weight: float
  def recommend(gaps: Mapping[str, float], resources: Sequence[Resource], limit: int = 5) -> list[Recommendation]
  ```

- [ ] **Step 1: Write failing tests.** Scorer: `test_all_matched_is_100`, `test_none_matched_is_0`, `test_known_value` (weights 0.25/0.15/0.60, matching the first two gives 40.0), `test_clamped`, `test_rejects_negative_nan_inf_zero_sum` (parametrised), `test_unknown_matched_ids_ignored`. Classifier: statuses for hit / uncertain / neither; evidence present for matched (method keyword, similarity None) and uncertain (method semantic), `None` for potentially_missing; `test_empty_hits_all_potentially_missing_score_zero` (Review Focus 4); `test_potential_score_half_weight`. Resources: ranks by summed gap weight, ties by title, `limit` respected, resources covering no gap skill excluded, empty gaps gives `[]`.
- [ ] **Step 2:** Run, expect FAIL.
- [ ] **Step 3:** Implement as pure functions; `recommend` counts each gap skill once per resource and reports `covered_skill_ids` sorted by weight descending.
- [ ] **Step 4:** Run, expect PASS.

### Task 5: Resume parser with upload guards

**Files:**
- Create: `backend/app/parsing/resume.py`, `backend/tests/unit/conftest_files.py` helpers (or fixtures in `conftest.py`) that build PDF (reportlab), DOCX (python-docx), blank-page PDF (no text layer), many-page PDF, zip-bomb DOCX in memory
- Test: `backend/tests/unit/test_parser.py`

**Interfaces:**
- Produces:
  ```python
  MAX_BYTES = 10 * 1024 * 1024; MAX_PAGES = 40; MAX_DOCX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024; PARSER_VERSION = "1"
  class ParseError(Exception): code: str   # one of the parser-owned error codes
  @dataclass(frozen=True) class ParsedResume: text: str; page_count: int | None; kind: Literal["pdf","docx"]
  def parse_resume(data: bytes) -> ParsedResume   # signature takes bytes only: the filename is never available to it
  ```

- [ ] **Step 1: Write failing tests.** Happy paths: text PDF and DOCX return their text. Errors by code: `b"hello"` and a PNG header give `unsupported_format`; 10 MB + 1 byte gives `file_too_large`; 41-page PDF gives `too_many_pages`; blank-page PDF gives `no_text_layer`; truncated PDF (`%PDF-1.4` then garbage) and a ZIP that is not a DOCX (no `word/document.xml`) give `corrupt_file` / `unsupported_format` respectively; DOCX-named content that is actually a PDF still parses by magic bytes (name is irrelevant); `test_zip_bomb_docx_rejected` (small zip whose `word/document.xml` inflates beyond `MAX_DOCX_UNCOMPRESSED_BYTES`) gives `file_too_large` quickly without allocating the payload (Review Focus 2). `test_signature_has_no_filename` asserts `inspect.signature(parse_resume).parameters` equals `{"data"}` (Review Focus 5).
- [ ] **Step 2:** Run, expect FAIL.
- [ ] **Step 3:** Implement: size check first, then sniff magic bytes; for DOCX inspect `zipfile.ZipFile` infolist `file_size` before reading; for PDF open with pdfplumber, count pages before extracting; wrap library exceptions into `corrupt_file`; text that is empty after `strip()` is `no_text_layer` for PDF and `corrupt_file`-free empty-text handling for DOCX (a DOCX with no text returns empty text; the service handles it as score 0).
- [ ] **Step 4:** Run, expect PASS.

### Task 6: Core config, errors and safe logging

**Files:**
- Create: `backend/app/core/config.py`, `backend/app/core/errors.py`, `backend/app/core/logging.py`
- Test: `backend/tests/unit/test_core.py`

**Interfaces:**
- Produces:
  ```python
  class Settings(BaseSettings): database_url: str = "sqlite:///./skillbridge.db"; data_dir: Path = Path("../data"); matcher_mode: Literal["keyword","hybrid"] = "keyword"; resume_ttl_hours: int = 24; semantic_threshold: float = 0.75; embedding_model: str = "BAAI/bge-small-en-v1.5"; log_level: str = "INFO"
  def get_settings() -> Settings   # lru_cached
  STATUS_BY_CODE: dict[str, int]    # decision 5
  class AppError(Exception): code: str; message: str; status_code: int   # constructor AppError(code, message=None) looks up status and a default message
  class SensitiveKeyFilter(logging.Filter)   # replaces values of keys "resume" and "payload" (case-insensitive, nested dict/extra) with "[redacted]"
  def configure_logging(level: str) -> None
  ```

- [ ] **Step 1: Write failing tests.** `test_status_map_covers_all_nine_codes`; `test_app_error_defaults`; `test_filter_redacts_resume_and_payload_in_extra_and_dict_args`; `test_resume_text_never_reaches_logs` (log with caplog while passing a unique canary string via `extra={"resume": canary}` and via `%s` of a dict `{"payload": canary}`; assert canary not in any formatted record).
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement. **Step 4:** Run, expect PASS.

### Task 7: Database layer, migration, seed and TTL cleanup

**Files:**
- Create: `backend/app/db/{base.py,models.py,session.py,repositories.py}`, `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`, `backend/scripts/seed.py`
- Test: `backend/tests/unit/test_db.py`

**Interfaces:**
- Consumes: `Catalog` (Task 2), `Settings` (Task 6).
- Produces:
  ```python
  # models: Job, Skill, Resource, JobSkillRow (job_id, skill_id, weight), Analysis, AnalysisSkillEvidence (exact columns from Global Constraints)
  def make_engine(url: str) -> Engine; def make_session_factory(engine: Engine) -> sessionmaker[Session]
  def create_all_for_tests(engine: Engine) -> None
  class AnalysisRepository:
      def __init__(self, session: Session) -> None
      def add(self, analysis: AnalysisRecord) -> None
      def get(self, analysis_id: UUID) -> AnalysisRecord | None
      def delete(self, analysis_id: UUID) -> bool
      def delete_expired(self, now: datetime) -> int
  def seed_catalog(session: Session, catalog: Catalog) -> None   # idempotent upsert
  ```
  `AnalysisRecord` is a plain dataclass (id, job_id, score, potential_score, matcher_mode, parser_version, taxonomy_version, created_at, expires_at, evidence: list[SkillResult-like rows]).

- [ ] **Step 1: Write failing tests** (SQLite in-memory): round-trip add/get preserves every evidence row; `delete` removes evidence rows too (cascade); `delete_expired` removes only rows with `expires_at <= now` and returns the count; `seed_catalog` twice leaves counts unchanged; `test_no_resume_text_column` asserts no column in any table is named `text`, `resume` or `raw`.
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement (SQLAlchemy 2 typed `Mapped` models, UUID stored as `Uuid`, ON DELETE CASCADE). Write the Alembic migration by hand to match the models and add a test `test_migration_matches_models` that runs `alembic upgrade head` against a temp SQLite file and compares table/column names with `Base.metadata`. **Step 4:** Run, expect PASS.

### Task 8: API schemas, service and routes

**Files:**
- Create: `backend/app/schemas/{analysis.py,error.py,job.py}`, `backend/app/services/analysis_service.py`, `backend/app/api/{deps.py,routes_health.py,routes_jobs.py,routes_analyses.py}`, `backend/app/main.py`
- Test: `backend/tests/api/test_health.py`, `test_jobs.py`, `test_analyses.py`, `test_errors_and_logging.py`

**Interfaces:**
- Consumes: everything from Tasks 2-7.
- Produces:
  ```python
  class AnalysisService:
      def __init__(self, catalog: Catalog, matcher: SkillMatcher, session_factory: sessionmaker[Session], settings: Settings, now: Callable[[], datetime] = utcnow) -> None
      def analyze(self, data: bytes, job_id: str) -> AnalysisOut
  # Pydantic: ErrorOut{code, message}; JobSummaryOut; JobDetailOut; EvidenceOut{snippet,start,end,method,similarity}; SkillResultOut{skill_id,name,category,status,weight,evidence|None}; ResourceOut; AnalysisOut{id,job_id,job_title,score,potential_score|None,matcher_mode,parser_version,taxonomy_version,created_at,expires_at,skills,gaps,resources}
  def create_app(settings: Settings | None = None) -> FastAPI   # registers exception handler turning AppError/ParseError into {code,message} with the status map; mounts routers at /api/v1
  ```
  Routes in this task: `GET /health`, `GET /ready`, `GET /jobs`, `GET /jobs/{id}`, `POST /analyses`. Routes contain no logic; they call the service.

- [ ] **Step 1: Write failing tests** with `TestClient` and an in-memory SQLite seeded from the real `data/`: `/health` 200; `/ready` 200 with `{"status":"ready","checks":{"db":true,"data":true}}` and, with `data_dir` pointed at an empty dir, 503 with `{"status":"not_ready","checks":{...}}` (readiness is not one of the nine error codes); `/jobs` lists 3; `/jobs/{id}` includes weights; `/jobs/nope` is `not_found`; `POST /analyses` happy path with a generated text PDF returns 200, score in 0..100, every skill has a status and every non-missing skill has evidence whose `snippet[...]` contains the surface form; `test_each_error_code_and_status` parametrised over `unsupported_format`, `file_too_large`, `too_many_pages`, `no_text_layer`, `corrupt_file`, `unknown_job` asserting both the status from decision 5 and the exact `{code, message}` shape with no resume text in the body; `test_empty_text_docx_scores_zero` (Review Focus 4); `test_hostile_filename_ignored` (multipart filename `../../etc/passwd` and `a\x00b.pdf` still analyses fine); `test_log_never_contains_resume_text` (analyse a resume containing a canary and assert the canary is absent from `caplog.text`); `test_openapi_has_error_schema`.
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement. The service parses, normalises, extracts, classifies, scores, recommends top 5, and persists only the evidence snippets; the response is built from the same rows it stored. Reading the upload must stop at `MAX_BYTES + 1` so an oversized body is rejected without loading it all. **Step 4:** Run, expect PASS; `make lint` green.

### Task 9: Evaluation harness and the first 12 fixtures

**Files:**
- Create: `data/eval/fixtures/*.txt` (12 resumes), `data/eval/labels.json`, `backend/scripts/evaluate.py`, `backend/tests/eval/test_regression.py`
- Modify: `Makefile` (`make eval`)

**Interfaces:**
- Consumes: `load_catalog`, `SkillMatcher`, `classify`, `coverage_score`.
- Produces: `labels.json` = `{"cases": [{"id": str, "file": str, "job_id": str, "split": "dev"|"test", "true_skills": [skill_id], "expected_score": [lo, hi], "notes": str}]}`; `evaluate.py` prints per-case pass/fail and micro precision/recall/F1 for required skills, exit code 1 on any regression; function `evaluate(catalog, cases) -> EvalReport` importable by tests and later by Task 20.

- [ ] **Step 1:** Write the 12 synthetic resumes (4 per role; include alias use, negation, hobbies, a one-line resume, a skills-only list). Write `labels.json` by hand-checking each resume.
- [ ] **Step 2:** Write `test_regression.py::test_all_fixtures_match_expected_skills_and_score_range` (parametrised per case). Run, expect FAIL until the labels and extractor agree; fix data or extractor (never loosen a test to pass).
- [ ] **Step 3:** Implement `evaluate.py`; `make eval` runs it. Expect exit code 0.

### Task 10: Frontend foundation

**Files:**
- Create: `frontend/` via `create-next-app@14` (TypeScript, Tailwind, App Router, `src/` dir, ESLint), `frontend/src/lib/api.ts`, `frontend/src/lib/errors.ts`, `frontend/public/manifest.webmanifest`, `frontend/public/icons/*` (192, 512, maskable, generated as simple SVG-to-PNG), `frontend/vitest.config.ts`
- Test: `frontend/src/tests/api.test.ts`, `errors.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export type Status = "matched" | "uncertain" | "potentially_missing";
  export interface ApiError { code: ErrorCode; message: string }
  export class ApiRequestError extends Error { code: ErrorCode | "network_error"; status: number }
  export function listJobs(): Promise<JobSummary[]>
  export function createAnalysis(input: { resume: File; jobId: string }): Promise<Analysis>
  export function friendlyMessage(code: ErrorCode | "network_error"): string   // all 9 codes plus network_error, plain language; no_text_layer -> "This PDF looks scanned; export a text version"
  ```
  `tsconfig` has `"strict": true`; `NEXT_PUBLIC_API_BASE` defaults to `http://127.0.0.1:8000/api/v1`. Types in `api.ts` are hand-written to mirror `AnalysisOut` and checked against `backend`'s `/openapi.json` by a script `frontend/scripts/check-api-types.mjs` that fails if a field name drifts.

- [ ] **Step 1: Write failing tests:** `createAnalysis` posts multipart with `resume` and `job_id`, parses success, and throws `ApiRequestError` with the backend code on `{code,message}` errors and `network_error` when fetch rejects; `friendlyMessage` returns non-empty text for every code and the exact scanned-PDF sentence.
- [ ] **Step 2:** Run `npm test`, expect FAIL. **Step 3:** Implement. **Step 4:** Run `npm test`, `npm run lint`, `npx tsc --noEmit`, expect green. Disable the Next.js telemetry prompt (`NEXT_TELEMETRY_DISABLED=1`).

### Task 11: Frontend screens and components

**Files:**
- Create: `frontend/src/app/{layout.tsx,page.tsx,analyze/page.tsx,results/[id]/page.tsx}`, `frontend/src/components/{Hero,HowItWorks,LimitationsNote,Dropzone,RoleSelect,SubmitButton,ScoreGauge,SkillCard,EvidenceSnippet,GapList,ResourceCard,DisclaimerStrip,FormulaPanel}.tsx`
- Test: `frontend/src/tests/dropzone.test.tsx`, `result-cards.test.tsx`

**Interfaces:**
- Consumes: `lib/api.ts` (Task 10). Phase A's results page renders the analysis inline right after `POST` (the spec's "Results (inline result)"); because `GET /analyses/{id}` arrives in Phase B, Phase A passes the result via `sessionStorage` keyed by id and the page falls back to an empty state with a link to Analyze when absent.
- Produces: `Dropzone({ onFile, onError })` rejects files over 10 MB and non-PDF/DOCX by extension and MIME before upload with `friendlyMessage("file_too_large" | "unsupported_format")`; `EvidenceSnippet({ snippet, start, end, matchStart, matchEnd })` highlights the matched span.

- [ ] **Step 1: Write failing tests:** Dropzone accepts a 1 MB PDF, rejects 10 MB + 1 and `.png`, is operable by keyboard (Enter/Space opens the picker); `ScoreGauge` renders the word "coverage" and never "probability"; `DisclaimerStrip` contains both disclaimer sentences; `SkillCard` shows weight, status column placement and a `<mark>` around the matched span; `GapList` is sorted by weight descending; `FormulaPanel` is collapsed by default and expands with a button (`aria-expanded`).
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement with the `frontend-design` skill guiding visual choices (clear hierarchy, three-column skill board that stacks on phones, high-contrast palette, focus rings, loading/empty/error states, SDG 8 and SDG 9 statement on Home). **Step 4:** Run tests, lint, `tsc`, `npm run build`, expect green.

### Task 12: Docker, Compose, CI and docs

**Files:**
- Create: `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`, `docs/{architecture.md,requirements.md,threat_model.md,ml_evaluation.md}`, `docs/decisions/0001-keyword-first-matcher.md`, `docs/decisions/0002-pwa-not-native.md`, `docs/decisions/0003-synthetic-eval-labels.md`, full `README.md`
- Test: `backend/tests/unit/test_deploy_files.py`

**Interfaces:**
- Produces: Compose services `db` (postgres:16, volume, healthcheck), `api` (runs `alembic upgrade head`, `scripts/seed.py`, then uvicorn on `0.0.0.0` inside the container but published as `127.0.0.1:${API_PORT:-8000}:8000`), `web` (published `127.0.0.1:${WEB_PORT:-3000}:3000`); both Dockerfiles create and switch to a non-root user. CI jobs: backend (uv, `make lint`, `make test`, `make eval`), frontend (npm ci, lint, tsc, vitest, build), compose-config check.

- [ ] **Step 1: Write failing tests** `test_deploy_files.py`: parse `docker-compose.yml` with PyYAML and assert every published port string starts with `127.0.0.1:`; both Dockerfiles contain a `USER` line that is not `root`; `.github/workflows/ci.yml` parses and references `make test` and `make eval`; `.env.example` lists every key of `Settings`.
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Write the files; the threat model includes the pre-exposure checklist from §5 (auth, TLS, CORS allow-list, rate limits, upload scanning, log review). **Step 4:** Run tests; run `docker compose config -q` and a Dockerfile lint (hadolint if installed, else skip and say so).

### Task 13: Phase A gate (end to end)

**Files:**
- Create: `e2e/playwright.config.ts`, `e2e/tests/happy_and_bad.spec.ts`, `e2e/package.json`

- [ ] **Step 1:** Write two Playwright specs against the running stack: (a) upload a generated synthetic resume PDF, pick Junior Backend Engineer, see coverage, three columns, both disclaimers and at least one highlighted snippet; (b) upload a `.png` and see the plain-language unsupported-format message with no network request to the API.
- [ ] **Step 2:** Start the stack locally without Docker (uvicorn on 8000 with SQLite, `next start` on `WEB_PORT=3100`), run the specs, expect PASS. Fix defects through systematic debugging, not by weakening assertions.
- [ ] **Step 3:** Run the gate checklist: `make lint test eval`, frontend `npm test && npm run build`, e2e green, `docker compose config -q`. Note anything unverified (Docker up) for the final report.

---

## Phase B: Usable product (gate: pasted JDs work, `/results/[id]` reloads, at least 30 labelled fixtures, 6 roles)

### Task 14: Taxonomy to 150+, six roles, 40+ resources

**Files:**
- Modify: `data/skills.json` (150-200 hand-authored skills with aliases, descriptions, `prerequisites` where obvious such as `sql` before `postgresql`, `case_sensitive` for English-word names), `data/jobs.json` (add `full-stack-developer`, `ml-ai-engineer`, `devops-engineer`), `data/resources.json` (40+ entries, 2+ per skill that any role requires, `ci-cd` and `agile` first)
- Create: `backend/scripts/check_links.py`
- Test: `backend/tests/unit/test_catalog.py` (extend): `test_taxonomy_has_150_plus_skills`, `test_every_role_skill_has_two_resources`, `test_prerequisites_reference_existing_skills_and_have_no_cycles`

- [ ] **Step 1:** Add the failing tests, run, expect FAIL. **Step 2:** Author the data. **Step 3:** `check_links.py` HEADs/GETs each resource URL with a short timeout and prints non-2xx; set `last_verified_at` to `2026-11-23` only for links that passed; drop or replace the rest. **Step 4:** Run tests, `make eval`, expect green; record sources in `docs/architecture.md` under "Data provenance".

### Task 15: Paste-a-JD, reload, delete and skills endpoints

**Files:**
- Modify: `backend/app/services/analysis_service.py`, `backend/app/schemas/analysis.py`, `backend/app/api/routes_analyses.py`
- Create: `backend/app/api/routes_skills.py`, `frontend/src/components/JobTextArea.tsx`, `frontend/src/app/results/[id]/page.tsx` (fetches from API)
- Test: extend `backend/tests/api/test_analyses.py`; add `frontend/src/tests/job-text.test.tsx`

**Interfaces:**
- Produces: `AnalysisService.analyze(data: bytes, job_id: str | None, job_text: str | None) -> AnalysisOut` (exactly one of `job_id`/`job_text`, else `unknown_job`); a pasted JD becomes a synthetic job `custom` whose required skills are the taxonomy skills found in the JD, each weighted `1/n` (equal weights, deterministic; documented in `docs/architecture.md`); A JD in which no taxonomy skill is recognised raises `AppError("unknown_job", "We could not find any known skills in that job description.")` with status 422 (a documented exception to the status map, since the nine codes are fixed). `GET /analyses/{id}` (404 `not_found`, 410 `expired`), `DELETE /analyses/{id}` (204; 404 if absent), `GET /skills`.

- [ ] **Step 1: Write failing tests:** JD happy path; both or neither of `job_id`/`job_text` errors; JD with only unknown words errors; `GET` returns exactly what `POST` returned; `GET` after TTL (injected clock) is `expired`; `DELETE` then `GET` is `not_found` and evidence rows are gone; non-UUID id is `not_found`; `GET /skills` lists id, name, category.
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement; Analyze page gets the Resume/Paste-JD tab; Results page loads by id so a refresh survives. **Step 4:** Run backend and frontend tests, expect PASS.

### Task 16: Actionable extras on the explainable pipeline

**Files:**
- Create: `backend/app/ml/whatif.py`, `backend/app/ml/roadmap.py`, `backend/app/ml/tips.py`, `backend/app/ml/categories.py`; routes in `routes_analyses.py`; `frontend/src/components/{WhatIf,Roadmap,ResumeTips,CategoryRadar}.tsx`
- Test: `backend/tests/unit/test_whatif.py`, `test_roadmap.py`, `test_tips.py`, `test_categories.py`; `backend/tests/api/test_extras.py`

**Interfaces:**
- Consumes: `SkillResult`, `Job`, `Catalog`.
- Produces:
  ```python
  def what_if(job: Job, results: Sequence[SkillResult], add: str) -> WhatIf        # WhatIf{added_skill_id, before: float, after: float, delta: float}; adding an already matched or non-required skill gives delta 0
  def build_roadmap(results: Sequence[SkillResult], catalog: Catalog) -> list[RoadmapStep]   # gaps by weight desc, a gap's unmet prerequisite is inserted before it (SQL before PostgreSQL), each skill once
  def resume_tips(text: str) -> list[Tip]            # rule-based: no "skills" heading, no digits in bullet lines, under 150 or over 1,200 words, no email/phone pattern; each tip has code, message
  def category_coverage(job: Job, results: Sequence[SkillResult], catalog: Catalog) -> dict[str, float]   # weighted coverage per category 0..100
  POST /analyses/rank-roles   # multipart resume only; scores every role, returns [{job_id, title, score}] sorted desc, ties by title
  GET /analyses/{id}/what-if?add=<skill_id>   # 404 not_found for unknown analysis; 422 unknown_job-free error code "unknown_skill"? use existing "not_found" for an unknown skill id
  ```
  Resume tips need the text, which is never stored, so tips are computed during `POST /analyses` and returned in that response only (documented limitation); `GET /analyses/{id}` omits `tips`. The `roadmap` and `category_coverage` fields are derived from stored evidence and appear in both.

- [ ] **Step 1: Write failing tests:** what-if matches a hand-computed delta (adding `docker` with weight 0.08 to a 60.0 score gives 68.0); roadmap puts `sql` before `postgresql` and never duplicates; tips fire exactly on crafted resumes and stay silent on a good one; category coverage sums correctly; rank-roles order and tie rule; API tests for both endpoints.
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement; add Roadmap and Resume tips tabs and a category radar (SVG, no chart library) to Results. **Step 4:** Run, expect PASS.

### Task 17: 30 labelled fixtures and the Phase B gate

**Files:**
- Modify: `data/eval/labels.json`, add `data/eval/fixtures/*.txt` up to 30 across all 6 roles (about 20 dev, 10 test; edge cases: aliases, negation, hobbies, one-line resume, a skills-only list, a punctuation-free resume, non-English-name skills); about 10 are hand-written paraphrase cases
- Create: `backend/scripts/make_fixture_pdfs.py` (optional PDF renderings used by one parametrised API test)

- [ ] **Step 1:** Write the fixtures and labels (single author; `notes` field says so). **Step 2:** `make eval` and the regression test; investigate every failure as either a data error or a genuine extractor bug (systematic debugging), never by loosening expectations. **Step 3:** Phase B gate: all backend/frontend/e2e suites green, reload test passes in Playwright, `check_links.py` clean.

---

## Phase C: Semantic tier (gate: keyword vs hybrid compared on the held-out test split with confidence intervals, `model_unavailable` tested, threshold choice documented)

### Task 18: Embedder, vector cache and semantic matcher

**Files:**
- Create: `backend/app/ml/semantic.py`
- Modify: `backend/pyproject.toml` (extra group `semantic`: sentence-transformers, numpy)
- Test: `backend/tests/unit/test_semantic.py` (fast tests with a stub encoder), `backend/tests/unit/test_semantic_real.py` (marked `@pytest.mark.model`, skipped unless the model is cached)

**Interfaces:**
- Produces:
  ```python
  class Encoder(Protocol): def encode(self, texts: Sequence[str]) -> np.ndarray   # L2-normalised rows
  class ModelUnavailable(Exception): ...
  class SentenceTransformerEncoder:  # lazy load in __init__-free first call; raises ModelUnavailable on any load failure
  def chunk_resume(text: str, max_tokens: int = 64) -> list[tuple[int, int]]   # spans of sentences/bullets, long ones split at word boundaries so no chunk exceeds max_tokens
  def skill_vectors(skills: Mapping[str, Skill], encoder: Encoder, cache_dir: Path, model_name: str) -> dict[str, np.ndarray]   # cache key = sha256(model_name + skill text); only missing vectors are encoded
  def find_uncertain(text: str, missing_skill_ids: Iterable[str], vectors: Mapping[str, np.ndarray], encoder: Encoder, threshold: float) -> dict[str, Evidence]   # best chunk per skill at or above threshold; method "semantic"; snippet bounded to 240 chars
  ```

- [ ] **Step 1: Write failing tests** with a deterministic stub encoder (hash-based unit vectors with hand-planted near neighbours): chunks never exceed 64 tokens; cache hit avoids a second `encode` call and a changed skill description invalidates only its own entry; skills at exactly the threshold are included, just below are not; only skills in `missing_skill_ids` are considered; evidence carries similarity and offsets into the original text; `SentenceTransformerEncoder` raises `ModelUnavailable` when the model name does not exist (offline-safe: uses a nonsense local path, no network).
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement. **Step 4:** Run; then download the real model once (`uv run --extra semantic python -c ...`) and run the `model`-marked test to see real similarity values; record the observed score distribution for the threshold range (model card advice: bge scores cluster high, so the sweep range starts near 0.6).

### Task 19: Hybrid mode wiring and UI

**Files:**
- Modify: `backend/app/services/analysis_service.py`, `backend/app/api/deps.py`, `backend/app/schemas/analysis.py`, `backend/app/main.py` (lifespan warm-up is lazy; no load at import), frontend `ScoreGauge.tsx`, `SkillCard.tsx`, Results page
- Test: extend `backend/tests/api/test_analyses.py`; `frontend/src/tests/hybrid.test.tsx`

**Interfaces:**
- Produces: with `MATCHER_MODE=hybrid` the response has `matcher_mode: "hybrid"`, `potential_score`, and `uncertain` skills with semantic evidence; with `keyword` `potential_score` is `null`. If the encoder raises `ModelUnavailable`, the API returns `503 model_unavailable` and never produces a keyword-only result silently. `/ready` reports `model` readiness only when mode is hybrid.

- [ ] **Step 1: Write failing tests** with an injected stub encoder: hybrid returns uncertain skills, potential score is at least the keyword score and equals the half-weight formula; a failing encoder gives 503 `model_unavailable` with the standard body; keyword mode never touches the encoder (assert zero calls); stored evidence round-trips `method` and `similarity`; frontend shows keyword score and potential score side by side with the second labelled "estimate" and renders the Uncertain column only in hybrid.
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement. **Step 4:** Run backend and frontend suites, expect PASS.

### Task 20: Threshold sweep and head-to-head evaluation

**Files:**
- Modify: `backend/scripts/evaluate.py` (modes `--matcher keyword|hybrid`, `--sweep`, `--split dev|test`, `--bootstrap N`)
- Create: `backend/scripts/compare_tiers.py`, `docs/ml_evaluation.md`, `data/eval/results/*.json` (committed run outputs)
- Test: `backend/tests/eval/test_metrics.py`

**Interfaces:**
- Produces: `micro_prf(tp, fp, fn) -> (precision, recall, f1)` with zero-division defined as 0.0; `bootstrap_ci(per_case_counts, n=2000, seed=7, alpha=0.05) -> dict[str, tuple[float, float]]` resampling cases with replacement; `compare_tiers(...)` reports keyword and hybrid precision/recall/F1 with 95% CIs on the held-out test split, the fraction of `uncertain` skills that were truly present, latency median and p95 over 50 runs with and without the embedding model on this machine (named in the report).

- [ ] **Step 1: Write failing tests:** known counts give known P/R/F1; zero-division cases; bootstrap is deterministic for a fixed seed and its interval contains the point estimate; a toy dataset where hybrid recovers a missed skill yields higher recall.
- [ ] **Step 2:** Run, expect FAIL. **Step 3:** Implement. Sweep thresholds 0.60 to 0.90 in 0.02 steps on the dev split only, pick the threshold maximising dev F1 with ties broken toward the higher threshold, write it to `Settings.semantic_threshold`'s default, then run once on the test split. **Step 4:** Write `docs/ml_evaluation.md`: method, the sweep table, test results with CIs, latency, and the plain statement of whether hybrid helped, the fixtures' single-author and synthetic caveat, and "preliminary prototype evaluation" where the count of independently labelled cases is below 30.

---

## Audit and release (after Phase C)

### Task 21: Audits and verification

- [ ] **Step 1:** `make lint test eval` and frontend lint, `tsc`, tests, build; coverage report for `backend/app` (target at least 90 percent on `ml`, `parsing`, `core`).
- [ ] **Step 2:** Security and dependency audits: `bandit -r backend/app`, `pip-audit`, `npm audit --omit=dev`, Semgrep (local rules, if CLI available) over `backend` and `frontend`; triage each finding and fix or document.
- [ ] **Step 3:** Run `/security-review` and the code-review skill (`superpowers:requesting-code-review`) over the whole tree; apply the `simplify` pass; fix confirmed findings via TDD.
- [ ] **Step 4:** Accessibility and PWA: Lighthouse (chrome-devtools MCP) on Home, Analyze and a Results page at mobile width; fix contrast, label and manifest issues; verify the keyboard path on the Dropzone.
- [ ] **Step 5:** API contract pass with the Postman plugin skills (collection or OpenAPI lint of `/openapi.json`) for status codes and error bodies.
- [ ] **Step 6:** Apply `superpowers:verification-before-completion`: re-run every gate command fresh and report real outputs, including what could not be verified (Docker `up`, Postgres-only behaviour, real usability study).

### Task 22: Phase D follow-ups (documented, not built here)

- [ ] Write `docs/roadmap-phase-d.md` listing: auth and per-user history behind a feature flag, PDF export, mentor cohort view, usability study protocol (SUS plus "what would you do next?"), final report, slides, recorded demo; plus the open questions from §9 that still need the team's answers (real deadlines, extra roles, faculty preference, demo machine).
