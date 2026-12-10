# Threat model

NEXUS LABS handles resumes, which contain personal data. This document says what is protected,
what could go wrong, what already stops it, and what must happen before the app is reachable by
anyone other than the person running it.

**Scope today:** a single user on their own machine, everything bound to `127.0.0.1`. Accounts are
**off by default** (`ENABLE_AUTH=false`), so there is no authentication and any result id reads
its result until it expires. Accounts can be switched on (`ENABLE_AUTH=true`); what that does and
does not protect is in **Accounts (optional)** below.

## Assets

| Asset | Where it lives | Sensitivity |
| --- | --- | --- |
| The uploaded resume file | Request body only; never written to disk by the app (Starlette may spool a large upload to a temp file for the duration of the request) | High |
| Extracted resume text | Memory of one request | High |
| Evidence snippets (at most 240 characters each) | `analysis_skill_evidence.snippet`, browser `sessionStorage`, and the PDF a user chooses to download | Medium |
| Scores and skill statuses | `analyses`, `analysis_skill_evidence` | Low |
| Passwords | Never stored. Only a salted PBKDF2-HMAC-SHA256 hash in `users.password_hash` | High |
| Session tokens | The browser holds the token; the database holds only its SHA-256 | High |

Raw resume text is never stored. A database `CHECK` caps every snippet at 240 characters, and a
test fails if any table gains a column named like a text blob.

## Trust boundaries

Browser to API (untrusted file and form fields) · API to PDF/DOCX parser libraries (untrusted
bytes) · API to database · API to the Python packages it imports.

## Threats and mitigations

| Threat | Mitigation | Verified by |
| --- | --- | --- |
| Oversized upload exhausts disk or memory | ASGI body limit (10 MB + 1 MiB) enforced while streaming, then a 10 MB file limit in the parser | `test_oversized_*`, `test_file_over_10_mb_*` |
| Zip bomb inside a DOCX | Declared uncompressed sizes summed and capped at 20 MB before opening; entry count capped at 2,000 | `test_zip_bomb_*` |
| PDF or DOCX that inflates to gigabytes when parsed (a 400 KB PDF cost about 1 GB of memory before this control; a 10 MB one could take the host down) | Parsing runs in a separate `spawn`ed worker process with an address-space limit (`PARSER_MEMORY_LIMIT_MB`, default 1024) and a deadline (`PARSER_TIMEOUT_SECONDS`, default 30). A bomb fails inside the worker and is reported as `corrupt_file`; a worker that is too slow, crashes or fails unexpectedly is killed and replaced, and every 50 files it is replaced anyway. Replies are JSON, never pickle. Checked in Docker: a 917 KB file inflating to 900 MB got a 422 in about a second and the container stayed at about 150 MiB | `test_a_decompression_bomb_is_refused_by_the_memory_limit`, `test_a_decompression_bomb_is_a_clean_422_and_the_api_keeps_working`, `test_the_worker_does_not_load_the_web_app_or_the_models` |
| DOCX text hidden in structures a simple reader skips, or XML that expands | `word/document.xml` is read as XML (content controls, text boxes once, nested tables, tracked insertions; never deleted text), entities are not resolved, and reading stops at 5 MB of XML, 200,000 blocks or 500,000 characters | `tests/unit/test_docx_text.py` |
| Text that grows when normalised (one ligature becomes eighteen characters) | The 500,000-character cap is applied again to the normalised text, and the semantic tier reads at most 400 chunks | `test_text_that_normalising_grew_past_the_cap_is_not_analysed`, `test_only_the_first_chunks_*` |
| PDF with a huge page tree | Pages counted lazily and the count capped at 40 before page objects are built | `test_more_than_40_pages_*` |
| File whose name or type lies | Format decided only by magic bytes; the filename and content type are never read | `test_signature_has_no_filename`, `test_content_decides_*` |
| Path traversal through the filename | The filename never reaches any file operation | `test_hostile_filenames_are_ignored` |
| Resume text in logs | Handler filter redacts `resume` and `payload` keys and caps message length; parsing libraries pinned to WARNING (pdfminer logs raw content at DEBUG); unexpected exceptions log only their type | `test_resume_text_never_reaches_the_logs` |
| Resume text in error bodies | Every error is `{code, message}` with fixed messages; FastAPI's default 422 body (which echoes input) is replaced | `test_each_error_code_*`, `test_missing_fields_*` |
| Resume text kept after use | Only snippets stored; results expire after `RESUME_TTL_HOURS`; expired rows deleted at startup and on every analysis | `test_delete_expired_*` |
| XSS through resume text rendered in the UI | Snippets are rendered as React text, never as HTML | `EvidenceSnippet` test with an `<img onerror>` payload |
| Malicious learning-resource links | HTTPS with a real hostname only; `javascript:`, `data:`, `file:` rejected at load; links open with `rel="noopener noreferrer"` | `test_rejects_bad_resource_urls`, `ResourceCard` test |
| Cross-origin calls from other websites | CORS allow-list of the web origin only, `GET`/`POST`/`DELETE`, the `Content-Type` and `Authorization` headers, no credentials | `test_cors_allows_only_the_configured_origins`, `test_a_browser_may_send_the_authorization_header` |
| Somebody else's result read with a guessed id | With accounts on, the ownership check lives in the service and answers `not_found` (never `forbidden`, which would confirm the id exists) | `test_another_user_cannot_read_somebody_elses_result` |
| Guessing passwords, or finding out which usernames exist | Sign-in does one password hash whether or not the name exists (a decoy hash), so the response time does not reveal it; five wrong passwords for a name refuse further attempts for 15 minutes (`too_many_attempts`, 429), counting unknown names the same way; registration is limited to 20 new accounts a minute overall. The counters live in memory, per process: they are reset by a restart and multiplied by the number of workers. A side effect is that someone can lock a known name out for 15 minutes by guessing at it | `test_an_unknown_name_costs_one_password_hash_like_a_known_one`, `test_the_attempt_after_the_limit_is_refused`, `test_registering_is_limited_overall` |
| An unauthenticated caller using a route that reads a resume | With accounts on, every route that accepts a resume (analyse and rank-roles) needs a session | `test_ranking_roles_needs_a_session_when_accounts_are_on` |
| A stolen database giving away live sessions | Only the SHA-256 of a session token is stored | `test_the_session_is_stored_as_a_hash` |
| A stolen database giving away passwords | Only a salted PBKDF2-HMAC-SHA256 hash is stored, with a per-user random salt | `test_a_password_is_never_stored_in_the_clear` |
| A token leaking into logs or history | The token travels in the `Authorization` header, never in a URL | `test_sends_the_token_when_signing_out` |
| An account name being used to find out who has an account | Usernames are lower-cased, and signing in gives the same answer for an unknown name and a wrong password | `test_signing_in_as_an_unknown_user_gives_the_same_answer` |
| More personal data leaving the machine in a shared document | The PDF is built from the response model alone: no file name, no raw resume text, no user id | `test_the_pdf_never_carries_raw_resume_text_beyond_the_stored_snippets` |
| Container escape or privilege use | Non-root users, all capabilities dropped, `no-new-privileges`, database not published | `test_deploy_files.py` |
| Stale or vulnerable dependencies | `pip-audit`, `npm audit`, Semgrep and Bandit are run in the audit stage; see the report in the repository root notes | audit stage |

## Accounts (optional)

`ENABLE_AUTH` is **false by default**. With it false the app has no accounts at all and behaves
exactly as it did before they were added: anyone who has a result id can read that result until
it expires. That is the documented behaviour of a single-user local tool, not an oversight.

With `ENABLE_AUTH=true`:

- a result belongs to the person who made it; another person's result answers `not_found`;
- `GET /analyses` is the caller's own history;
- passwords are stored only as a salted PBKDF2-HMAC-SHA256 hash (600,000 rounds by default, from
  the standard library, so no password-hashing dependency is added);
- a session is an opaque 32-byte random token in the `Authorization: Bearer` header; only its
  SHA-256 is stored, and sessions expire after `SESSION_TTL_HOURS`.

**What accounts do not give you.** They are ownership, not a security perimeter:

- the app still binds to `127.0.0.1` and has no TLS, so a token travels in clear text over
  loopback;
- there is no rate limiting, so a password can still be guessed quickly;
- there is no email, no password reset and no second factor;
- the token lives in `localStorage`, so any script running on the page can read it;
- turning accounts on makes results made before it *unowned*, and an unowned result is not
  readable by anyone.

For anything beyond a single person on their own machine, the pre-exposure checklist below still
applies in full.

## Known risk: Next.js 14

The specification mandates Next.js 14. Its last release (14.2.35) has published advisories that
are fixed only in 15.5.x and 16.x, including image-optimizer remote code execution, Server
Component and Server Action denial of service, and server-side request forgery in rewrites and
Server Actions. Mitigations in place:

* the Image Optimization API is disabled (`images.unoptimized`), and the app uses no Server
  Actions, rewrites, middleware or custom server;
* the web app is bound to `127.0.0.1`.

These reduce exposure; they do not remove the vulnerable code. **Do not expose the web app
beyond localhost on Next.js 14.** Upgrading to a patched major (16.x recommended) is a small
change for this app (the pages are simple), but it moves `params` to a Promise and React to 19,
so it is a deliberate decision for the team rather than something done silently.

## Audit results

Run on 2026-11-23 over the final tree: Bandit, `pip-audit` and Semgrep (Python, security-audit,
OWASP Top Ten, TypeScript, React and Dockerfile packs, also over the compose file and CI) report
nothing outstanding. Findings that were fixed along the way: the link checker could open any URL
scheme, CI actions were pinned to mutable tags, and pdfminer logged raw resume text at DEBUG. An
axe-core scan of Home, Analyze and Results found one WCAG 2.5.3 violation (the drop area's
accessible name differed from its visible text), now fixed; all three pages pass WCAG 2.2 AA on
desktop and phone. `npm audit` for production dependencies reports only Next.js 14 (and PostCSS,
which it bundles), as described above. Aikido, Endor, SonarQube and Postman scans need account
sign-in and were not run.

## Not covered yet

* Accounts exist but are off by default, and they are ownership rather than a security perimeter
  (see above). There is no rate limiting, no TLS, no password reset and no second factor.
* No antivirus or content scanning of uploads beyond format and size checks.
* The containers were built and run end to end against PostgreSQL 16 (an analysis, a what-if, a
  role ranking, a PDF download and the account flow), but only on this development machine: the
  hardening in the compose file has not been reviewed by anyone else.
* The semantic model is downloaded from Hugging Face once, by `make install` or the image build.
* Scanned PDFs still answer `no_text_layer`: there is no OCR.

## Pre-exposure checklist

Complete every item before the app is reachable by anyone but its owner.

- [ ] Upgrade Next.js to a patched major version and re-run the frontend tests and build.
- [ ] Add authentication and per-user result ownership; stop returning results to anyone who has the id. *(Accounts are implemented and off by default: switch `ENABLE_AUTH` on, then work through the rest of this list.)*
- [ ] Put the app behind TLS and set the CORS allow-list to the real origin only.
- [ ] Add rate limiting for uploads and analyses. *(Sign-in and registration are limited, and parsing has a deadline; upload volume is not limited. Use a reverse proxy.)*
- [ ] Scan uploads (for example with an antivirus engine). *(Parsing already runs in a memory-limited worker process; it is not a security sandbox, so a parser exploit would still run as the API's user inside the container.)*
- [ ] Replace the local default database password and keep secrets out of the image and repository.
- [ ] Review log output on the deployed system at `INFO` and `DEBUG` for resume content.
- [ ] Confirm the retention period (`RESUME_TTL_HOURS`) with the people whose data is processed.
- [ ] Run `pip-audit`, `npm audit`, Bandit and Semgrep again and resolve or document every finding.
- [x] Rebuild and run the containers (`docker compose up --build`) and check the health endpoints.
