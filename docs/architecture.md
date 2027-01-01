# Architecture

This document is the source-of-truth architecture review for the current
`exam-cv` backend. It covers the HTTP API, the LangGraph workflow, the three
AI operations (Analyze, Deep Match, and Rewrite), persistence, authentication,
credits, templates, and PDF generation.

The code has more than one generation of documentation. In particular, the
current analyzer output is **flat**, not the older nested
`job_vs_resume_analysis_class` shape. The request flows and schemas below follow
the Python files in this repository, not the older examples in `README.md`.

## 1. System at a glance

The service accepts a PDF resume and an optional job description. It can:

1. produce a compact ATS/readiness analysis;
2. run an opt-in, detailed job-description match; and
3. rewrite the resume into one of eleven LaTeX templates and compile a PDF.

The primary runtime is a FastAPI process. The browser frontend is not tracked in
this repository (`.gitignore` excludes `frontend/`), but `app.py` can serve a
built `frontend/dist` directory when one is supplied by the deployment.

### Entry points

| Entry point | File | Current role |
|---|---|---|
| Web API | `app.py` | FastAPI application, CORS, health routes, routers, and optional static SPA mount. |
| Web UI | `frontend/` | External/ignored React application; not present in this clone. |
| Local CLI | `extras/main.py` | Legacy file-dialog experiment. It is not part of the API import closure and is out of sync with the current graph input contract. |
| Experimentation GUI | `extras/local_workflow.py` | Legacy single-file graph/GUI experiment. Its node wrappers still expect older agent return shapes and should not be treated as a production-equivalent runner without updating them. |
| Template seeder | `extras/data/resume_templates/seed_templates.py` | Manual PostgreSQL seed for the template catalog. |

`extras/` also contains deprecated templates, alternate provider clients, an
empty candidate-profile stub, and a fully commented-out v2 schema. None of those
extras are imported by `app.py`.

## 2. Components and dependency direction

```mermaid
flowchart LR
    Client[Browser or HTTP client] --> API[api/routes]
    API --> Controllers[api/controllers]
    Controllers --> Graph[graphs/ LangGraph]
    Graph --> Agents[agents/]
    Agents --> LLM[llms/gemini.py]
    LLM --> Gemini[Google Gemini]
    Graph --> Templates[data/resume_templates + utils/mapping]
    API --> Repositories[database/operations]
    Repositories --> DB[(PostgreSQL)]
    API --> Credits[services/credits.py]
    Credits --> DB
    API --> PDF[utils/latex_compiler.py + utils/pdf_preview.py]
    PDF --> Cloudinary[(Cloudinary preview)]
    API --> Auth[api/controllers/auth.py + utils/jwt.py]
    Auth --> DB
```

The intended dependency direction is:

```text
app.py
  -> api/routes/*          HTTP parsing, dependencies, status mapping
       -> api/controllers/* orchestration and error mapping
            -> graphs/*     workflow state and node orchestration
                 -> agents/* provider-specific structured-model wrappers
                      -> llms/* provider clients and usage callbacks
            -> database/operations/* raw-SQL repositories
                 -> database/db.py lazy SQLAlchemy engine
            -> services/credits.py reservation and usage accounting
            -> utils/*      PDF, LaTeX, JWT, identity, and template helpers
```

Routes contain HTTP concerns; controllers contain application orchestration;
repositories contain SQL; workflow nodes contain graph behavior. There is no
separate service layer for resume analysis yet—`services/` currently contains
the credit accounting service.

### Import-time and startup behavior

The current startup behavior is intentionally lazy in several places:

- `config/settings.py` constructs `Settings` at import and requires a non-empty
  `JWT_SECRET_KEY`. If `OTP_HASH_SECRET` is empty, it falls back to the JWT
  secret (`config/settings.py:91-98`).
- `database/db.py` exposes a lazy engine proxy. The actual SQLAlchemy engine is
  created on first database use, not merely by importing the module.
- `llms/gemini.py` caches provider clients by `(model_name, max_tokens)`. Model
  registry rows are inserted/looked up through `get_or_create_model` when a
  model ID is requested, rather than for every provider-client construction.
- Agent model wrappers are lazy singletons protected by locks
  (`agents/analyzer_agent.py`, `agents/deep_match_agent.py`, and
  `agents/resume_rewrite_agent.py`).
- `utils/mapping.py` eagerly imports all eleven template modules when the graph
  is imported.
- `utils/cloudinary_upload.py` configures the process-wide Cloudinary SDK at
  import through `config/cloudinary.py`.
- `app.py` imports `database.migrations.create_tables` but does **not** call
  `create_all_tables()`. Schema creation is a separate manual deployment step.

## 3. HTTP API surface

Protected resume and profile endpoints use the bearer access token returned by
login; `/templates` is public. The auth route module defines the request models
inline; `extras/models/schemas/auth.py` is unused.

### Application and authentication routes

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | No | Liveness response. |
| GET | `/api` | No | API root message. |
| POST | `/auth/register` | No | Register and send an email-verification OTP. |
| POST | `/add/user` | No | Backward-compatible registration alias. |
| POST | `/auth/verify-email` | No | Verify an email OTP. |
| POST | `/auth/resend-verification-otp` | No | Resend verification OTP with cooldown/account-enumeration protections. |
| POST | `/auth/login` | No | Verify credentials and issue access/refresh tokens. |
| POST | `/login/user` | No | Backward-compatible login alias. |
| POST | `/auth/refresh` | No | Rotate a refresh token and issue a new token pair. |
| POST | `/auth/logout` | No | Revoke the session identified by a refresh token. |
| POST | `/auth/forgot-password` | No | Send a password-reset OTP without revealing account existence. |
| POST | `/auth/reset-password` | No | Reset password, consume OTP, and revoke existing sessions. |
| GET | `/auth/me` | Bearer | Return `user_id`, credit entitlement, and available credits. |
| GET | `/my/profile` | Bearer | Backward-compatible profile alias with the same payload. |

### Resume routes

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/analyze_resume` | Bearer | Multipart PDF + optional `job_description`; run compact Analyze and persist the result. |
| POST | `/deep_match` | Bearer | Multipart optional PDF + `analysis_id` + required `job_description`; run detailed match without persisting the detailed result. |
| POST | `/rewrite_resume` | Bearer | Multipart PDF + `template_id` + optional JD/analysis reuse; run Analyze/Rewrite and persist a generated resume. |
| GET | `/analysis-history` | Bearer | List compact analyses for the authenticated user. |
| GET | `/rewrite-history` | Bearer | List generated resumes and their preview/metadata. |
| GET | `/generated-rewrites/{new_resume_id}/pdf` | Bearer | Download the exact generated PDF, owner-checked. |
| GET | `/generated-resumes/{resume_id}/pdf` | Bearer | Deprecated lookup of the newest render for a source resume. |
| GET | `/templates` | No | List template rows from `resume_templates`. |

There is no `GET /resumes` route in the current backend.

## 4. Request lifecycles

### 4.1 Compact Analyze: `POST /analyze_resume`

```mermaid
sequenceDiagram
    participant C as Client
    participant R as api/routes/resume.py
    participant P as utils/pdf_read.py
    participant K as api/controllers/resume.py
    participant G as graphs/resume_workflow.py
    participant L as Gemini
    participant D as database/operations

    C->>R: PDF + optional job_description + Bearer
    R->>R: reserve_credit(user_id, "analyze")
    R->>P: save temporary upload and extract text
    P-->>R: resume_text, file_name
    R->>K: analyze_resume(data, job_description)
    K->>G: invoke(scope=1, compact guidelines)
    G->>L: structured CoreAnalysisOutput
    L-->>G: ats_score, feedback, suggestions, JD fields
    G-->>K: compact analysis + ai_usage
    K-->>R: response with usage removed from public payload
    R->>D: save_analysis_result (resume + analysis transaction)
    R->>D: commit_operation (usage ledger)
    R-->>C: resume_id, analysis_id, scores, and prose feedback
```

Important details:

- The route validates only the filename suffix (`.pdf`) and non-empty content;
  it reads the upload into memory and writes a temporary file
  (`api/routes/resume.py:38-55`).
- `utils/pdf_read.py` uses `pypdf` and concatenates page text. Empty extraction,
  including a scanned/image-only PDF, raises `ValueError` and becomes HTTP 400.
- The controller supplies `COMPACT_ANALYSIS_GUIDELINES` and a default JD marker
  when no real JD is provided (`api/controllers/resume.py`).
- The graph runs only the `analyze` node because `scope=1` routes directly to
  `END`.
- `save_analysis_result` inserts the `resumes` and `resume_analysis` rows in one
  transaction (`database/operations/resume_flow.py`).
- The public response contains `resume_id`, `analysis_id`,
  `has_job_description`, `ats_score`, `feedback`, `suggestions`,
  `job_vs_resume_analysis` (a string), and `analysis_match_score` (an integer).
  `ai_usage` is consumed for accounting and is not returned.

### 4.2 Detailed Deep Match: `POST /deep_match`

Deep Match is a standalone node invocation, not an additional edge in the
compiled Analyze/Rewrite graph.

1. The route reserves a `deep_match` credit operation.
2. If `analysis_id` is supplied, it loads that analysis and its raw resume text
   through an owner-scoped query. Otherwise, an uploaded PDF is required.
3. The controller rejects an empty JD and invokes `deep_match` with the full
   `data/guidelines.py` document.
4. The model returns `DeepMatchOutput`: a fit score, detailed feedback, matching,
   missing, weakly demonstrated, and do-not-add-without-evidence keyword lists,
   prioritized issue lists, strengths, and recommended positioning.
5. Usage is committed, but the detailed result is **not inserted into
   `resume_analysis` or a detail table**. The response echoes the supplied
   `analysis_id` when one was provided; an uploaded-only Deep Match has no new
   persisted analysis ID.

This is the main extension point for richer, reusable analysis results.

### 4.3 Rewrite: `POST /rewrite_resume`

```mermaid
flowchart LR
    Upload[PDF upload] --> Extract[pypdf text extraction]
    Extract --> Reuse{analysis_id supplied?}
    Reuse -->|yes, owner + normalized text match| Skip[Analyze node returns saved analysis]
    Reuse -->|no| Analyze[Analyze node calls Gemini]
    Skip --> Rewrite[Rewrite node calls Gemini]
    Analyze --> Rewrite
    Rewrite --> Assemble[template assemble with extracted candidate identity]
    Assemble --> Compile[pdflatex in a fresh temp directory]
    Compile --> Preview[PyMuPDF page-1 PNG]
    Preview --> UploadPreview[Cloudinary upload]
    UploadPreview --> Save[resume/analysis/generated rows in one transaction]
    Save --> Response[generated IDs + PDF URL + preview URL]
```

The route always requires a new PDF upload, even when reusing an analysis. If
`analysis_id` is present, it verifies ownership, optional `source_resume_id`, and
normalized equality between the stored raw text and the uploaded text before
passing the saved compact analysis into the graph (`api/routes/resume.py:216-237`).

The rewrite node:

- validates `template_id` against `template_map`;
- sends the original text, compact feedback, selected template, and rewrite
  guidelines to the rewrite model;
- extracts candidate identity from the original text with
  `utils/candidate_info.py`;
- calls the template's `assemble(..., info=...)` function; and
- returns `max(original_ats_score, rewritten_ats_score)` plus LaTeX and rewrite
  change metadata (`graphs/nodes.py:160-188`).

After the graph returns, the route compiles the PDF, renders page one, uploads
the preview, and calls `save_rewrite_result`. With a reused analysis, no duplicate
source resume or compact analysis is inserted; the generated row links to the
original source resume, and the existing analysis is reused logically. There is
no generated-to-analysis foreign key. Without reuse, both source rows are
inserted in the same transaction as the generated row.

The exact generated PDF is stored in `generated_resumes.pdf_data` and served by
`GET /generated-rewrites/{new_resume_id}/pdf`. The legacy source-ID route returns
the newest generated row for that source.

## 5. AI contracts and prompts

### 5.1 Compact Analyze

`models/structured_outputs.py::CoreAnalysisOutput` is the current analyzer
schema. It contains only:

- `ats_score`: integer 1–100;
- `feedback`: short prose, at most 90 words by prompt description;
- `suggestions`: three to five concrete improvements, at most 90 words by prompt
  description;
- `job_vs_resume_analysis`: a string, at most 60 words by prompt description;
- `analysis_match_score`: integer 0–100.

There is no nested JD object in this schema. `graphs/nodes.py:105-112` copies
these fields directly into graph state. When no JD is present, the prompt asks
the model to set the match score to `0` and say that no job matching was
performed (`graphs/nodes.py:36-49`). Consequently, the current API uses `0` for
both “not assessed” and a genuine zero match; a future contract should consider
a nullable score plus `has_job_description`.

The fast path uses the condensed rules in `data/compact_guidelines.py`, not the
full 31-section guideline document. The full document remains the Deep Match
prompt input.

### 5.2 Deep Match

`DeepMatchOutput` is the richest current schema. It includes:

- `analysis_match_score` and `job_analysis_feedback`;
- `matching_keywords`, `missing_keywords`,
  `weakly_demonstrated_keywords`, and `do_not_add_without_evidence`;
- `key_strengths`, `high_priority_issues`, `medium_priority_issues`, and
  `low_priority_issues`;
- `recommended_positioning`.

The prompt asks for evidence-based classifications, but the schema stores term
lists rather than structured evidence spans or citations for each term. That is
a useful place to add verifiable provenance.

### 5.3 Rewrite

`RewriteOutput` contains `ats_score`, `latex_code`, `changes_summary`, and
`improvements_made`. The graph returns the change metadata in state, but the
current HTTP rewrite response does not expose `rewrite_changes_summary` or
`rewrite_improvements_made`.

### 5.4 Provider and usage tracking

All three agents currently use `ChatGoogleGenerativeAI` through
`llms/gemini.py`, with structured output supplied by LangChain. Model names,
temperature, timeout, retries, and token limits come from `config/settings.py`.
Mistral and NVIDIA clients exist only under `extras/llms/` and are not active
API dependencies.

`llms/usage_tracking.py` attaches a LangChain callback to each invocation. It
captures token usage when supplied by the provider, latency, finish reasons, and
errors. `_invoke_with_usage` turns recognized truncation finish reasons into
`TruncatedOutputError`, which the controller maps to HTTP 422. Usage is then
persisted through `services/credits.py` and `database/operations/ai_usage.py`.

## 6. LangGraph workflow and state

`graphs/resume_workflow.py` compiles this graph:

```text
START -> analyze -> conditional_node
                         | scope == 1
                         +--> END
                         +--> rewrite -> END (scope != 1)
```

`graphs/agent_states.py` defines a `TypedDict` with optional keys for:

- input: `data`, `guidelines`, `job_description`, `has_job_description`, `scope`,
  `resume_format`;
- compact analysis: `ats_score`, `feedback`, `suggestions`,
  `job_vs_resume_analysis`, `analysis_match_score`;
- rewrite: `latex_code`, `rewrite_changes_summary`,
  `rewrite_improvements_made`;
- reuse/accounting: `reused_analysis`, `analysis_reused`, `ai_usage`;
- standalone Deep Match: `deep_match`.

The `analyze` node returns a saved `reused_analysis` without calling the analyzer
when one is supplied. The `rewrite` node always calls the rewrite model. The
standalone `deep_match` node is called directly by the controller and is not part
of the compiled graph.

## 7. Templates, identity, and PDF pipeline

### 7.1 Template subsystem

`utils/mapping.py` discovers `data/resume_templates/template_*.py` and builds
three dictionaries keyed by the numeric suffix (`1` through `11`):

- `template_map`: full prompt skeleton;
- `format_rules_map`: model output rules;
- `assemble_map`: final LaTeX assembly function.

Each template exposes `format`, `format_rules`, `BODY_MARK`, and
`assemble(model_output, info=None)`. The model is asked to rewrite only the body;
assembly discards the model's preamble/header and reattaches the locked template
with a freshly rendered header.

Shared identity and escaping logic lives in `data/resume_templates/_common.py`:

- `esc`/`fill` handle LaTeX escaping and token substitution;
- `resolve_info` normalizes optional candidate fields and supplies visible
  placeholders when information is missing;
- `render_header` builds email, phone, location, and link markup.

`utils/candidate_info.py` performs best-effort regex extraction from the first
lines of the original resume text. It does not use the account profile for
identity, and missing fields degrade to placeholders rather than another user's
details.

Templates 2–5 use `eso-pic` page furniture for sidebar backgrounds/rules so the
sidebar can continue across pages. The production compiler makes one
`pdflatex` pass; tests explicitly guard this single-pass behavior.

The database catalog and filesystem template index are separate. The seeder uses
`template_key` values such as `template_1`, while the rewrite route uses the
numeric `template_id` directly against `template_map`. The seeder does not assign
the numeric primary key, so deployments must ensure the database IDs and file
indices stay aligned.

### 7.2 PDF and preview pipeline

`utils/latex_compiler.py`:

- creates a fresh temporary directory;
- writes the assembled `.tex` file;
- runs `pdflatex -interaction=nonstopmode -halt-on-error` with a 120-second
  timeout;
- copies uniquely named PDF and TeX artifacts to the system temp directory; and
- removes the fresh build directory in `finally`.

`utils/pdf_preview.py` uses PyMuPDF (`fitz`) to render page one at 1.5× to a PNG.
`utils/cloudinary_upload.py` uploads that PNG under a request-unique public ID.
The route removes temporary upload, PDF, TeX, and preview files in `finally`.

The compiled PDF bytes are persisted in PostgreSQL; the preview URL is persisted
in `generated_resumes.preview_img_url`. A host therefore needs a `pdflatex`
binary and writable temp storage for rewrite requests, but the durable PDF does
not depend on a particular container filesystem.

## 8. Persistence and schema

`database/db.py` creates one lazy SQLAlchemy engine from `DATABASE_URL`.
Repositories use raw `sqlalchemy.text()` statements and explicit transactions;
there is no ORM models layer for database rows.

`database/migrations/create_tables.py::create_all_tables()` makes 23 DDL calls:
20 table-creation functions, two idempotent `ALTER` operations, and one credit
wallet trigger setup. It is not run automatically by `app.py`; run it explicitly
against each environment. The schema uses PostgreSQL features such as `IDENTITY`,
`JSONB`, `TIMESTAMPTZ`, `INET`, `LATERAL`, and PL/pgSQL triggers, so the default
`sqlite:///resume_agent.db` setting is not a compatible schema target.

### Tables

| Group | Tables | Current use |
|---|---|---|
| Accounts and access | `users`, `auth_sessions`, `auth_otps` | Registration, email verification, login sessions, refresh rotation, password reset. |
| Credits and usage | `credit_wallets`, `credit_transactions`, `ai_usage_events` | Wallet cache, append-only reservation/release ledger, and model usage/cost events. |
| Resume data | `resumes`, `resume_analysis`, `generated_resumes` | Source text, compact analysis, LaTeX/PDF/preview output. |
| Reference data | `resume_templates`, `llm_models` | Template picker and provider/model registry. |
| Reserved or tracing schema | `candidate_profiles`, `job_descriptions`, `prompt_versions`, `analysis_runs`, `workflow_steps`, `llm_requests`, `resume_analysis_scores`, `analysis_feedback_items`, `resume_version` | Tables exist, but the current Analyze/Deep Match/Rewrite paths do not populate them. |

The compact `resume_analysis` row stores only the five public analysis values
plus resume/model/run references. The richer score and feedback-item tables are
available for a future structured-analysis implementation but are not written by
the current nodes.

`get_analysis_history` returns resume ID, filename, timestamps, and compact
analysis fields, but not `analysis_id`. `get_rewrite_history` joins the latest
analysis for a source resume through a `LATERAL` subquery; it does not store an
explicit generated-to-analysis foreign key, so multiple analyses for one source
can make the displayed analysis ambiguous.

## 9. Authentication, credits, and accounting

### Authentication

`api/controllers/auth.py` implements:

- Argon2 password hashing through `pwdlib`;
- normalized email addresses and password length checks;
- numeric OTP generation, HMAC-hashed OTP storage, expiry, attempt limits, and
  resend cooldowns;
- access and refresh JWTs with `sub`, `type`, and `exp` claims;
- SHA-256-hashed refresh tokens in `auth_sessions`;
- refresh-token rotation and revocation; and
- an owner/existence check in the bearer guard.

Development email fallback can log OTPs when SMTP is not configured; production
requires actual email delivery. Secrets must be supplied through environment
configuration, not committed to the repository.

### Credits and usage

Every Analyze, Deep Match, and Rewrite route reserves an operation before doing
work. The default entitlement is `unlimited`, so those accounts reserve zero
credits and are never blocked. Metered accounts are checked against their wallet
and charged through an append-only ledger. Route exception handlers normally
release the reservation; the upload-validation edge case is listed below.

`services/credits.py::commit_operation` writes one `ai_usage_events` row per
reported model invocation, including token counts, latency, retry/failure fields,
truncation, status, and optional estimated cost. A reused analysis produces a
zero-token `reused` event. Cost estimation is disabled unless both Gemini rate
settings are configured.

## 10. Configuration and deployment assumptions

Key settings in `config/settings.py` include:

- `DATABASE_URL`, `DB_ECHO`;
- `JWT_SECRET_KEY`, `JWT_ALGORITHM`, access/refresh expiry;
- SMTP and OTP settings;
- `GOOGLE_API_KEY` and the three AI model/token/timeout/retry settings;
- Cloudinary URL or its component credentials;
- CORS origins and `APP_ENV`;
- credit costs, default entitlement/balance, and optional Gemini cost rates.

`.env.example` documents the expected variables. `Dockerfile.vercel` installs
Python dependencies and TeX Live packages and starts Uvicorn; `vercel.json`
routes traffic to that container service. A deployment still needs:

1. a reachable, migrated PostgreSQL database;
2. a non-empty JWT secret and appropriate OTP/SMTP configuration;
3. Gemini credentials for AI operations;
4. Cloudinary credentials for rewrite previews;
5. `pdflatex` and writable temporary storage for rewrites; and
6. a built frontend directory if the API process should serve the SPA.

## 11. Tests and verification coverage

The tracked tests are:

- `tests/test_templates.py`: mapping, per-call identity, placeholder behavior,
  candidate extraction, single-pass compilation, page count/blank-page checks,
  and sidebar furniture checks for all templates. Tests requiring `pdflatex`
  skip when the binary is unavailable.
- `tests/test_resume_flow.py`: rewrite response IDs/URLs, unique preview IDs,
  no persistence after compile failure, exact generated-PDF lookup, preview
  upload options, and LaTeX timeout handling.
- `tests/conftest.py`: sets a test-only JWT secret and import paths.

There are no tracked tests for analyzer quality, Deep Match output, PDF
extraction/OCR failures, authentication/OTP flows, credit ledger correctness,
usage callbacks, or end-to-end PostgreSQL persistence. `pytest` is not enabled in
`requirements.txt` (it is only a commented development dependency).

## 12. Current gaps and risks

These are code-derived observations, not assumptions about a deployed
environment:

1. **Rewrite analysis can be internally inconsistent.** `graphs/nodes.py:182-188`
   takes the maximum of the original and rewritten ATS scores but leaves the
   original feedback, suggestions, and JD match in state. The response can thus
   describe one resume version while the PDF contains another.
2. **Deep Match is not reusable history.** Its detailed result is not persisted,
   and `/analysis-history` omits `analysis_id`, making the reuse flow harder for
   clients to drive from history (`database/operations/resume_analysis.py:113-139`).
3. **The fast analyzer is intentionally shallow.** It returns prose plus two
   scores, while the detailed dimensions and keyword classifications exist only
   in the opt-in Deep Match path.
4. **No-JD and zero-match semantics are conflated.** The current prompt and
   schema use `analysis_match_score=0` when no JD was supplied.
5. **PDF ingestion is text-only and unbounded.** There is no OCR fallback, file
   size/page limit, or content-based PDF validation; uploads are read fully into
   memory.
6. **Reservation cleanup has an edge case.** Analyze and Rewrite reserve credits
   before `_save_upload_to_temp_pdf` enters their `try` blocks
   (`api/routes/resume.py:114-116` and `:202-210`), so an upload validation error
   can bypass the normal release path.
7. **Failed model usage can be lost.** The callback collects errors, but route
   exception handlers call `_release_failed` without the collected usage, and
   `_invoke_with_usage` raises before returning that usage to the route.
8. **The experimental harnesses are stale.** `extras/main.py` omits required
   graph state such as `scope`, and `extras/local_workflow.py` expects older
   `ResumeAgent` return values and nested analyzer fields.
9. **Template and history relationships need stronger keys.** Filesystem template
   numbers, database template IDs, and the latest-analysis lateral join are not
   explicit foreign-key relationships.
10. **LaTeX is generated from untrusted/model-influenced content.** Assembly
    escapes extracted identity fields, but the model-written body is not
    deterministically constrained here. Compilation should remain isolated and
    should add allowed-macro/content validation and resource limits.

## 13. How to improve resume analysis

The highest-value improvements are correctness and provenance improvements
first, then richer scoring, then ingestion and developer experience.

### P0 — Make analysis a versioned, structured result

Introduce a versioned Pydantic result containing:

- overall ATS/readiness score;
- separate dimension scores (parseability, JD alignment, technical evidence,
  impact, clarity/credibility);
- structured issues with `category`, `priority`, `problem`, `why`, `fix`, and
  `evidence` fields;
- keyword entries with `term`, `status`, `requiredness`, and evidence references;
- `has_job_description`, model name, prompt version, and analysis version.

Keep a compact HTTP projection for the fast path if needed, but persist the full
result. Use the existing `resume_analysis_scores` and
`analysis_feedback_items` tables or a JSONB result column rather than leaving
that schema unused.

### P0 — Make Rewrite evaluate the same artifact it returns

Do not use `max(original_score, rewritten_score)` as a substitute for analysis
of the rewritten resume. Either:

- run a post-rewrite analysis on the extracted text of the generated PDF and
  return that analysis with explicit `original_*` and `rewritten_*` fields; or
- clearly label the current score as the original score and do not present it as
  the rewritten resume's score.

Recompute JD alignment and feedback for the same version, and persist the
relationship between source analysis, rewrite, and post-rewrite evaluation.

### P0 — Persist Deep Match and expose stable IDs

Save the detailed Deep Match result with its source resume, optional source
analysis, JD hash/text, model, and prompt version. Return a new `analysis_id` for
an uploaded-only Deep Match too. Add `analysis_id` to `/analysis-history` and use
an explicit analysis ID in rewrite-history joins instead of “latest analysis for
this resume.”

### P1 — Add evidence and deterministic checks around the LLM

The LLM should explain and prioritize findings, while deterministic code should
check the facts that can be checked cheaply:

- extract JD requirements and preferred terms with required/preferred weighting;
- normalize technology synonyms (for example, `JS`/`JavaScript`) without
  conflating distinct technologies;
- classify terms as demonstrated, weakly demonstrated, missing, or unsupported;
- attach exact resume snippets, page/section offsets, or bullet IDs as evidence;
- validate score ranges, issue priorities, keyword categories, and no-JD behavior
  in Pydantic and route tests; and
- flag unsupported recommendations instead of allowing the model to invent
  metrics or technologies.

### P1 — Improve PDF extraction and scoring calibration

Add an OCR fallback for scanned PDFs, layout-aware text extraction, and explicit
extraction-quality metadata. Build a small labeled evaluation set with human
ratings for ATS parseability, role fit, technical evidence, and impact. Measure
score correlation, citation precision, false positives, and rewrite factuality;
calibrate the rubric against that set rather than tuning only prompt wording.

Consider making `analysis_match_score` nullable when no JD was supplied, so “not
assessed” is distinguishable from a real zero match. Version that API change.

### P2 — Improve reliability and operability

- Put upload validation inside the reservation `try/finally` so every reservation
  is released exactly once.
- Persist failed invocation usage and make retry/attempt accounting reflect
  provider retries.
- Add upload size/page limits and content validation.
- Run LaTeX in an isolated, resource-limited environment with no unnecessary
  shell access and validate allowed macros before compilation.
- Repair or explicitly deprecate the two `extras/` harnesses so they cannot drift
  silently from production contracts.
- Add analyzer, Deep Match, auth, credit, usage, and PostgreSQL integration tests.
- Consider asynchronous rewrite jobs because a rewrite currently chains two LLM
  calls, compilation, rasterization, upload, and database writes in one request.

A practical implementation order is: **structured schema + tests → rewrite score
consistency → Deep Match persistence → evidence/OCR → calibrated scoring and
async reliability work**.

## 14. Module reference

| Path | Responsibility |
|---|---|
| `app.py` | FastAPI app, CORS, health routes, router registration, optional SPA mount. |
| `api/routes/auth.py` | Auth request models, bearer dependency, auth/profile routes and aliases. |
| `api/routes/resume.py` | Upload handling, Analyze/Deep Match/Rewrite routes, history, templates, PDF downloads, credit boundaries. |
| `api/controllers/auth.py` | Registration, OTP, login, JWT guard, refresh/logout, password reset. |
| `api/controllers/resume.py` | Prompt selection, graph invocation, Deep Match invocation, HTTP error mapping. |
| `graphs/agent_states.py` | Workflow state schema. |
| `graphs/nodes.py` | Analyze, Deep Match, Rewrite, routing, prompt construction, usage/truncation handling. |
| `graphs/resume_workflow.py` | Compiled Analyze/Rewrite StateGraph. |
| `agents/*_agent.py` | Lazy structured Gemini model wrappers for Analyze, Deep Match, and Rewrite. |
| `llms/gemini.py` | Cached Gemini clients and model registry lookup. |
| `llms/usage_tracking.py` | Token/latency/finish/error callback and usage dictionaries. |
| `models/structured_outputs.py` | Compact Analyze, Deep Match, Rewrite, and credit entitlement schemas. |
| `data/compact_guidelines.py` | Fast Analyze and Rewrite rules. |
| `data/guidelines.py` | Full Deep Match review rubric. |
| `data/resume_templates/` | Eleven locked LaTeX templates and shared identity/header helpers. |
| `utils/mapping.py` | Filesystem template discovery and maps. |
| `utils/candidate_info.py` | Best-effort candidate identity extraction. |
| `utils/pdf_read.py` | `pypdf` text extraction. |
| `utils/latex_compiler.py` | Isolated `pdflatex` subprocess and artifact handling. |
| `utils/pdf_preview.py` | PyMuPDF page-one PNG rendering. |
| `utils/cloudinary_upload.py` | Preview upload and cleanup. |
| `database/db.py` | Lazy SQLAlchemy engine. |
| `database/migrations/` | Manual PostgreSQL schema creation and idempotent alterations. |
| `database/operations/` | Raw-SQL repositories for auth, resumes, analyses, generated output, templates, credits, and usage. |
| `services/credits.py` | Reservation, release, commit, and account-credit facade. |
| `tests/` | Template and rewrite-route regression tests. |
| `extras/` | Legacy CLI/GUI experiments, seeding, alternate providers, and dead code; not in the API import closure. |
