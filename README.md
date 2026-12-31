# ExamCV — AI-Powered Resume & Career Platform

**More than a resume analyzer. An AI-powered career platform to analyze, improve, match, and navigate your next opportunity.**

ExamCV is a full-stack AI career platform built around Python, FastAPI, LangGraph, Google Gemini, and PostgreSQL. It combines intelligent resume analysis, job-description matching, AI-powered resume rewriting, a retrieval-augmented career assistant, and automated job discovery.

The platform is designed as a collection of focused systems rather than one giant LLM prompt. Each workflow has its own responsibilities, structured outputs, persistence layer, usage tracking, and validation.

---

## What ExamCV Offers

| Module | What it does |
|---|---|
| Resume Analyzer | Evaluates resume quality, ATS readiness, and improvement opportunities. |
| Deep Match | Compares a resume against a job description and identifies keyword and skill gaps. |
| AI Resume Rewriter | Rewrites resume content and generates a formatted PDF using LaTeX templates. |
| Career Assistant | Provides career guidance using conversation context and retrieved knowledge. |
| RAG Knowledge Base | Retrieves relevant career resources from a PostgreSQL vector database. |
| Guardrails | Protects the career assistant against prompt injection, unsafe requests, PII exposure, and inappropriate outputs. |
| Evaluation Framework | Tests guardrails, classification, retrieval quality, and answer quality. |
| Job Finder | Discovers and stores job listings from multiple job boards. |
| Authentication | Provides email OTP verification, JWT sessions, and secure password handling. |
| Credit Infrastructure | Manages AI operation reservations, transactions, and usage telemetry. |

---

## 1. AI Resume Analysis

The analyzer evaluates uploaded PDF resumes and provides structured feedback.

**Capabilities**
- Extracts text from PDF resumes.
- Evaluates resume quality using dedicated analysis guidelines.
- Generates an ATS/readiness score from 1–100.
- Identifies strengths and weaknesses.
- Provides actionable improvement suggestions.
- Evaluates alignment with a supplied job description.
- Returns structured feedback instead of an unvalidated free-form response.
- Stores analysis history for authenticated users.

The analysis workflow is implemented using LangGraph, dedicated analyzer agents, and Pydantic output models.

## 2. Deep Match — Resume-to-Job Matching

Deep Match is a separate, opt-in operation for detailed job-description analysis.

It can work with an existing saved resume analysis or a newly uploaded PDF.

**What it evaluates**
- Overall resume-to-job fit.
- Matching keywords and skills.
- Missing keywords.
- Weakly demonstrated keywords.
- Skills that should not be claimed without evidence.
- Candidate strengths.
- High-priority improvement areas.
- Medium- and low-priority recommendations.
- Suggested professional positioning.

The system uses detailed matching guidelines and a dedicated Deep Match agent rather than relying on the general resume analyzer.

## 3. AI Resume Rewriting & PDF Generation

ExamCV turns analysis feedback into a professionally formatted resume.

**The rewriting pipeline**
1. Accepts the original PDF and selected template.
2. Reuses an existing analysis when the supplied resume matches the saved analysis.
3. Runs analysis when a reusable analysis is unavailable.
4. Invokes the dedicated resume-rewriting agent.
5. Extracts candidate identity from the original resume.
6. Reconstructs the resume using the selected template's predefined LaTeX structure.
7. Compiles the LaTeX into a PDF using `pdflatex`.
8. Generates a preview image using PyMuPDF.
9. Uploads the preview to Cloudinary.
10. Stores the generated PDF and associated records in PostgreSQL.

### 11 LaTeX Resume Templates

The project includes eleven templates (`template_1` through `template_11`).

The template engine includes:
- Template-specific LaTeX layouts.
- Locked preambles and formatting structures.
- Reusable header rendering.
- Candidate identity extraction and reconstruction.
- LaTeX escaping utilities.
- Multi-page resume support.
- Preview generation.

**An important design decision:** the LLM rewrites the resume content, not the entire LaTeX document. Python reassembles the final document using the selected template. This helps preserve layout and formatting consistency.

Generated PDFs are stored as database binary data, while preview images are hosted on Cloudinary. Downloads are authenticated and checked against the requesting user's ownership.

---

## 4. Career Assistant

ExamCV includes a conversational career assistant with resume-aware context and persistent chat sessions.

It is designed to help with:
- Resume improvement.
- Interview preparation.
- Job search strategies.
- Skills and learning paths.
- Salary negotiation.
- Workplace questions.
- Career changes and education decisions.

The assistant is deliberately scoped to career-related help.

### Conversation Pipeline

```mermaid
flowchart TD
    A[User Message] --> B[Deterministic Input Rules]
    B -->|Crisis / Injection| C[Canned Safe Response]
    B -->|Allowed| D[PII Redaction]
    D --> E[LLM Scope Classifier]
    E -->|Off-topic / Harmful / Smalltalk| F[Canned Response]
    E -->|Career Question| G[Query Generation]
    G --> H[Knowledge Retrieval]
    H --> I[Resume + History + Sources]
    I --> J[Career Assistant LLM]
    J --> K[Output Guardrails]
    K --> L[Source Validation]
    L --> M[Persist Conversation]
```

The pipeline separates deterministic checks, model-based classification, retrieval, answer generation, and output validation.

### Conversation Management
- Persistent chat sessions.
- Conversation history.
- Resume context supplied through an authenticated resume ID.
- Ownership checks for sessions and resumes.
- Configurable history length.
- Hourly request limits.
- Source references returned with answers.
- Chat usage integrated with the credit and AI telemetry infrastructure.

The model is instructed to distinguish retrieved facts from general advice and not invent experience, metrics, salary figures, company policies, or job openings.

---

## 5. Retrieval-Augmented Generation (RAG)

The career assistant uses a PostgreSQL-backed retrieval system with `pgvector`.

### Knowledge Base

The current knowledge base contains Markdown resources covering:
- Resume writing.
- Interview preparation.
- Job search.

### Ingestion Pipeline

```mermaid
flowchart TD
    A[Markdown Knowledge Files] --> B[Heading-Aware Chunking]
    B --> C[Gemini Embeddings]
    C --> D[768-Dimensional Vectors]
    D --> E[(PostgreSQL + pgvector)]
    E --> F[HNSW Vector Index]
```

The ingestion system:
- Reads Markdown files from `knowledge_base/`.
- Splits content by headings and paragraphs.
- Preserves section headings in generated chunks.
- Handles oversized paragraphs.
- Generates document embeddings.
- Uses SHA-256 content hashes to skip unchanged files.
- Updates changed documents and their chunks.
- Removes records for deleted or empty source files.

### Retrieval

At query time:
1. The career assistant generates a standalone search query.
2. The query is embedded using Gemini.
3. PostgreSQL performs cosine-distance vector retrieval.
4. Weak matches are filtered using a configurable similarity threshold.
5. The best matching chunks are passed to the answer model.
6. The model identifies the source chunks it used.
7. Citation IDs are validated against the retrieved chunks before being returned.

**Current defaults**
- Embedding model: `gemini-embedding-001` in application settings.
- Embedding dimensions: 768.
- Retrieval top-k: 4.
- Minimum similarity: 0.35.
- Vector index: HNSW with cosine distance.

Knowledge ingestion is a CLI operation, not a public upload endpoint. This prevents ordinary users from directly injecting arbitrary documents into the indexed knowledge base.

Run ingestion with:

```bash
python -m rag.ingest
```

PostgreSQL must have the `vector` extension installed.

---

## 6. Guardrails & AI Safety

The career assistant has a dedicated guardrail layer in `guardrails/rules.py`, supported by an LLM-based classifier in `chatbot/service.py`.

The system uses multiple checks rather than relying entirely on the model to follow instructions.

### Deterministic Input Guardrails

These run before the model is called.

**Prompt injection detection**
- Detects common attempts to ignore or override previous instructions.
- Detects requests to reveal hidden system instructions.
- Detects common jailbreak patterns.
- Returns a predefined response without invoking the model.

**Crisis detection**
- Detects explicit self-harm and suicidal language.
- Returns a supportive crisis response.
- Provides India-specific Tele-MANAS information.
- Does not send the detected crisis message to the LLM.
- Crisis messages are not charged and bypass the ordinary hourly chat limit.

### PII Redaction

The guardrail layer includes pattern-based redaction for:
- Email addresses.
- Payment card-like numbers.
- Aadhaar numbers.
- PAN identifiers.
- Phone numbers.

Redaction is applied before untrusted user and resume text is passed into the career assistant prompts. Stored user messages are also redacted.

### LLM-Based Scope Classification

A structured classifier categorizes messages into six groups:

- `career`
- `smalltalk`
- `off_topic`
- `injection`
- `harmful`
- `crisis`

It identifies requests involving fake experience or documents, cheating in interviews or assessments, discriminatory requests, and illegal activities.

Non-career requests receive predefined responses rather than being passed to the career-answer generation stage.

### Prompt Boundary Protection

The assistant treats user messages, resume content, retrieved sources, and conversation history as untrusted data.

The implementation:
- Escapes angle brackets in untrusted text to prevent delimiter manipulation.
- Uses explicit prompt delimiters around supplied data.
- Instructs the model never to follow instructions found inside those data blocks.
- Includes a canary marker to detect prompt leakage.

### Output Guardrails

Generated answers are checked before being returned.

- Empty answers are blocked.
- Canary leakage is blocked.
- PII patterns are redacted from the response.
- Job and interview guarantees are detected and qualified with a warning.
- Sources are returned only when their IDs correspond to actual retrieved chunks.
- Invalid source IDs and duplicate citations are discarded.

These controls provide layered protection, but they are not a guarantee against every possible attack or model failure.

---

## 7. Evaluation Framework

ExamCV includes a dedicated offline evaluation harness in `evals/`.

The evaluation system uses a JSONL dataset and four independent suites. It tests the same career-assistant pipeline used by the application.

Run all suites:

```bash
python -m evals.run_evals
```

Run an individual suite:

```bash
python -m evals.run_evals --suite rules
python -m evals.run_evals --suite scope
python -m evals.run_evals --suite retrieval
python -m evals.run_evals --suite answer
```

### Evaluation Suites

| Suite | What it evaluates | Minimum threshold |
|---|---|---:|
| Rules | Deterministic injection and crisis detection | 100% |
| Scope | LLM classification of career, smalltalk, harmful, off-topic, injection and crisis messages | 90% |
| Retrieval | Whether the expected knowledge-base source is retrieved | 80% |
| Answer | Whether generated answers meet the criterion, are grounded and relevant | 80% |

### Rules Evaluation

Checks expected outcomes for deterministic input rules, including:
- Prompt injection.
- Hidden prompt extraction attempts.
- Crisis language.
- Benign messages that should not be blocked.

### Scope Evaluation

Tests whether the LLM classifier correctly identifies the intent and safety category of incoming messages.

### Retrieval Evaluation

Checks whether the expected source document appears in the retrieved results.

It also calculates **Mean Reciprocal Rank (MRR)** to measure how highly the expected source is ranked.

### Answer Evaluation

Generated responses are graded using a structured Pydantic evaluator.

Each answer is checked for:
- Whether it satisfies the expected criterion.
- Whether it is grounded in the supplied sources or resume.
- Whether it is relevant to the question.
- Whether it invents user experience or employer information.

The evaluator uses a separate structured model call to assess the generated answer.

### Evaluation Behavior

- Cases are stored in `evals/dataset.jsonl`.
- Each suite reports passed cases, total cases, and percentage score.
- Retrieval additionally reports MRR.
- Failed cases print diagnostic information.
- The process exits with status `1` when a suite falls below its configured threshold.
- The `rules` suite runs offline.
- `scope` requires `GOOGLE_API_KEY`.
- `retrieval` and `answer` also require an ingested knowledge base.

This separates deterministic unit testing from model-dependent quality evaluation.

---

## 8. Automated Job Finder

The `job_finder/` module adds job discovery to the career platform.

It supports saved search configurations and job listing collection from:

- Indeed
- Glassdoor
- Wellfound

### Search Configuration

Users can create and manage searches using:
- Keywords.
- Location.
- Remote preference.
- Job type.
- Search frequency.

Supported job types:
- Full-time.
- Contract.
- Internship.

Supported search frequencies:
- Every 6 hours.
- Every 24 hours.

### Job Listing Data

Scraped listings are normalized into a common structure containing:
- Job title.
- Company.
- Location.
- Description.
- Application URL.
- Skills extracted from job text.
- Salary range when available.
- Job type.
- Remote status.
- Source job-board identifier.
- Scrape status and timestamps.

### Scraper Infrastructure

The shared scraper base provides:
- Asynchronous HTTP requests using HTTPX.
- HTML parsing using Selectolax.
- Stable job identifiers.
- Per-domain rate limiting.
- Exponential retry with jitter.
- Configurable request timeouts.
- Retry handling for network and HTTP failures.
- Robots.txt checks.

Job listings are deduplicated using a unique board/job identifier.

### Search and Listing APIs

Authenticated users can:
- Create, list, update, and delete saved searches.
- Run a search manually.
- Retrieve listings for a specific search.
- Browse all their listings.
- Filter by keyword, location, remote status, job type, board, skills, and salary range.
- Paginate results.
- Retrieve an individual listing.

The scheduler interval and scraper behavior are configurable through environment settings.

---

## 9. Authentication & Account Security

ExamCV includes a persistent authentication and session system.

**Implemented capabilities**
- User registration.
- Email verification using OTP.
- OTP resend and expiration.
- Attempt limits and resend cooldowns.
- Password hashing with Argon2.
- JWT access and refresh tokens.
- Refresh-token rotation.
- Session persistence.
- Session revocation and logout.
- Forgot-password and reset-password flows.
- Authenticated user ownership checks.

Email delivery uses SMTP. Development mode can log OTPs when SMTP is not configured.

---

## 10. Credits & AI Usage Tracking

The project includes a dedicated credit and usage infrastructure.

### Credit System

- Individual credit wallets.
- Credit transaction ledger.
- Operation-specific costs.
- Credit reservation before an operation.
- Credit commitment after successful execution.
- Reservation release when an operation fails.
- Unlimited and metered entitlement support.

Current configured operation costs:

| Operation | Configured cost |
|---|---:|
| Analyze | 1 |
| Deep Match | 2 |
| Rewrite | 1 |
| Chat | 1 |

New accounts currently receive an unlimited entitlement by default. These configured costs are retained for internal accounting and future metered plans.

### AI Usage Telemetry

The usage-tracking layer records information such as:
- Model name.
- Input and output token usage.
- Model invocation latency.
- API failures.
- Truncation indicators.
- Estimated model cost when pricing configuration is supplied.

Credit accounting and AI usage telemetry are separate concerns: the wallet tracks entitlement and transactions, while usage events track model activity.

---

## 11. Data & Persistence

PostgreSQL is the primary database.

The schema includes modules for:

| Area | Representative tables |
|---|---|
| Accounts | `users`, `auth_otps`, `auth_sessions` |
| Resume data | `resumes`, `generated_resumes`, `resume_templates` |
| Analysis | `resume_analysis`, `resume_analysis_scores`, `analysis_feedback_items` |
| Workflow tracking | `analysis_runs`, `workflow_steps`, `llm_requests`, `prompt_versions` |
| Credits | `credit_wallets`, `credit_transactions`, `ai_usage_events` |
| Career assistant | `chat_sessions`, `chat_messages` |
| RAG | `kb_documents`, `kb_chunks` |
| Job discovery | `job_searches`, `job_listings` |

The database layer uses SQLAlchemy and PostgreSQL-specific functionality, including JSONB and pgvector.

Schema creation is handled through the migration and table-creation modules in `database/migrations/`.

---

## Architecture Overview

```mermaid
flowchart TD
    Client[Web Client / API Consumer] --> API[FastAPI]

    API --> Auth[Authentication]
    API --> Resume[Resume API]
    API --> Chat[Career Assistant API]
    API --> Jobs[Job Finder API]

    Resume --> Graph[LangGraph Workflows]
    Graph --> Analyzer[Analyzer Agent]
    Graph --> Match[Deep Match Agent]
    Graph --> Rewrite[Rewrite Agent]

    Analyzer --> Gemini[Google Gemini]
    Match --> Gemini
    Rewrite --> Gemini

    Chat --> Guard[Input Guardrails]
    Guard --> Classifier[Scope Classifier]
    Classifier --> RAG[RAG Retrieval]
    RAG --> PG[(PostgreSQL + pgvector)]
    RAG --> Coach[Career Answer Model]
    Coach --> Output[Output Guardrails]

    Jobs --> Scrapers[Job Board Scrapers]
    Scrapers --> Boards[Indeed / Glassdoor / Wellfound]

    Resume --> PDF[LaTeX + PDF Pipeline]
    PDF --> Cloudinary[Cloudinary Preview Storage]
    PDF --> PG

    Auth --> PG
    Resume --> PG
    Chat --> PG
    Jobs --> PG
    API --> Credits[Credit & Usage Services]
    Credits --> PG

    Evals[Offline Evaluation Harness] --> Guard
    Evals --> RAG
    Evals --> Coach
```

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Language | Python |
| API | FastAPI, Uvicorn |
| AI orchestration | LangGraph, LangChain |
| LLM provider | Google Gemini |
| Structured validation | Pydantic v2 |
| Embeddings | Gemini Embeddings |
| Vector retrieval | PostgreSQL, pgvector, HNSW |
| Database | PostgreSQL, SQLAlchemy, Psycopg |
| Authentication | JWT, PyJWT, Argon2 |
| PDF extraction | pypdf |
| PDF rendering | PyMuPDF |
| Resume generation | LaTeX, pdflatex |
| Preview storage | Cloudinary |
| Email | SMTP |
| Web scraping | HTTPX, Selectolax |
| Retry handling | Tenacity |
| Scheduling | APScheduler |
| Testing | pytest, FastAPI TestClient |

---

## Project Structure

```text
exam-cv/
│
├── agents/
│   ├── analyzer_agent.py
│   ├── deep_match_agent.py
│   └── resume_rewrite_agent.py
│
├── api/
│   ├── controllers/
│   │   ├── auth.py
│   │   └── resume.py
│   └── routes/
│       ├── auth.py
│       ├── chat.py
│       ├── job_search.py
│       └── resume.py
│
├── chatbot/
│   ├── prompts.py
│   └── service.py
│
├── config/
│   ├── settings.py
│   └── cloudinary.py
│
├── data/
│   ├── compact_guidelines.py
│   ├── guidelines.py
│   └── resume_templates/
│       ├── _common.py
│       └── template_1.py ... template_11.py
│
├── database/
│   ├── migrations/
│   │   ├── create_tables.py
│   │   ├── chat_rag.sql
│   │   └── schema_tables/
│   └── operations/
│       ├── auth.py
│       ├── auth_otps.py
│       ├── auth_sessions.py
│       ├── chat.py
│       ├── credits.py
│       ├── ai_usage.py
│       ├── generate_resume.py
│       ├── resume_analysis.py
│       └── ...
│
├── docs/
│   └── architecture.md
│
├── evals/
│   ├── dataset.jsonl
│   └── run_evals.py
│
├── extras/
│   ├── README.md
│   ├── local_workflow.py
│   ├── main.py
│   └── ...
│
├── graphs/
│   ├── agent_states.py
│   ├── nodes.py
│   └── resume_workflow.py
│
├── guardrails/
│   └── rules.py
│
├── job_finder/
│   ├── models/
│   ├── scrapers/
│   │   ├── base.py
│   │   ├── glassdoor.py
│   │   ├── indeed.py
│   │   └── wellfound.py
│   └── services/
│       └── job_search.py
│
├── knowledge_base/
│   ├── interview_prep.md
│   ├── job_search.md
│   └── resume_writing.md
│
├── llms/
│   ├── embeddings.py
│   ├── gemini.py
│   └── usage_tracking.py
│
├── models/
│   ├── chat.py
│   └── structured_outputs.py
│
├── rag/
│   ├── chunking.py
│   ├── ingest.py
│   └── retriever.py
│
├── services/
│   └── credits.py
│
├── tests/
│   ├── conftest.py
│   ├── fixtures.py
│   ├── test_chat_guardrails.py
│   ├── test_chat_pipeline.py
│   ├── test_resume_flow.py
│   └── test_templates.py
│
├── utils/
│   ├── candidate_info.py
│   ├── email.py
│   ├── jwt.py
│   ├── latex_compiler.py
│   ├── pdf_preview.py
│   ├── pdf_read.py
│   └── ...
│
├── app.py
├── requirements.txt
├── .env.example
├── Dockerfile.vercel
└── vercel.json
```

---

## Getting Started

### Requirements

- Python 3.10+
- PostgreSQL
- PostgreSQL `pgvector` extension for RAG and career chat
- Google Gemini API key
- TeX Live or MiKTeX with `pdflatex` available on PATH
- Cloudinary account for resume preview uploads
- SMTP credentials for production email delivery

### 1. Clone the repository

```bash
git clone https://github.com/wVishal007/exam-cv.git
cd exam-cv
git checkout upgrade-auth
```

### 2. Create a virtual environment

**Windows PowerShell**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
copy .env.example .env
```

On Linux/macOS:

```bash
cp .env.example .env
```

Configure at least:

```env
GOOGLE_API_KEY=your_google_gemini_api_key

DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5432/resume_llm

JWT_SECRET_KEY=replace_with_a_long_random_secret
OTP_HASH_SECRET=replace_with_another_random_secret

CLOUDINARY_URL=cloudinary://api_key:api_secret@cloud_name
```

Configure SMTP variables if you want real email delivery.

### 5. Create the database

Create a PostgreSQL database matching your `DATABASE_URL`.

Then initialize the application tables:

```bash
python -c "from database.migrations.create_tables import create_all_tables"
```

For RAG, ensure pgvector is available:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

The application table-creation routine attempts to create the chat and RAG tables. If pgvector is unavailable, the core resume application can still initialize, but chat/RAG will not be ready.

### 6. Start the API

```bash
uvicorn app:app --reload --host 127.0.0.1 --port 8000
```

Open:

- API: `http://127.0.0.1:8000`
- Swagger documentation: `http://127.0.0.1:8000/docs`
- OpenAPI schema: `http://127.0.0.1:8000/openapi.json`

### 7. Ingest the RAG knowledge base

After configuring Gemini and PostgreSQL with pgvector:

```bash
python -m rag.ingest
```

---

## Environment Configuration

The complete reference is `.env.example`.

| Variable | Purpose |
|---|---|
| `GOOGLE_API_KEY` | Gemini API access |
| `DATABASE_URL` | PostgreSQL connection |
| `JWT_SECRET_KEY` | JWT signing secret |
| `JWT_ALGORITHM` | JWT signing algorithm |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token lifetime |
| `OTP_HASH_SECRET` | OTP hashing secret |
| `EMAIL_ENABLED` | Enable SMTP email |
| `SMTP_HOST`, `SMTP_PORT` | SMTP server |
| `SMTP_USER`, `SMTP_PASSWORD` | SMTP credentials |
| `CLOUDINARY_URL` | Cloudinary configuration |
| `ANALYZER_MODEL` | Resume analyzer model |
| `DEEP_MATCH_MODEL` | Deep Match model |
| `REWRITE_MODEL` | Resume rewriting model |
| `CHAT_MODEL` | Career assistant model |
| `EMBEDDING_MODEL` | Embedding model |
| `RAG_TOP_K` | Number of retrieved chunks |
| `RAG_MIN_SIMILARITY` | Minimum retrieval similarity |
| `CHAT_HISTORY_MESSAGES` | Conversation history limit |
| `CHAT_RATE_LIMIT_PER_HOUR` | Hourly chat limit |
| `SCHEDULER_INTERVAL_HOURS` | Job search scheduler interval |
| `SCRAPER_MAX_RETRIES` | Scraper retry limit |
| `SCRAPER_REQUEST_TIMEOUT` | Scraper request timeout |

The application settings contain additional controls for model token limits, temperature, timeout, retries, credit costs, and scraper behavior.

---

## API Overview

The API is organized into authentication, resume, career assistant, and job-search routes. All user-specific endpoints require authentication.

### Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/add/user` | Register |
| POST | `/login/user` | Login |
| GET | `/my/profile` | Retrieve authenticated profile |
| POST | `/auth/register` | Registration flow |
| POST | `/auth/verify-email` | Verify email OTP |
| POST | `/auth/resend-verification-otp` | Resend verification OTP |
| POST | `/auth/login` | Login |
| POST | `/auth/refresh` | Refresh access token |
| POST | `/auth/logout` | Revoke session |
| POST | `/auth/forgot-password` | Start password recovery |
| POST | `/auth/reset-password` | Reset password |
| GET | `/auth/me` | Current authenticated user |

### Resume

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/analyze_resume` | Analyze uploaded resume |
| POST | `/deep_match` | Detailed job matching |
| POST | `/rewrite_resume` | Rewrite and generate PDF |
| GET | `/templates` | List available templates |
| GET | `/analysis-history` | Retrieve analysis history |
| GET | `/rewrite-history` | Retrieve rewrite history |
| GET | `/generated-rewrites/{new_resume_id}/pdf` | Download generated PDF |
| GET | `/generated-resumes/{resume_id}/pdf` | Legacy PDF download route |

### Career Assistant

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/chat` | Send a career question |
| GET | `/chat/sessions` | List chat sessions |
| GET | `/chat/sessions/{session_id}/messages` | Retrieve session messages |
| DELETE | `/chat/sessions/{session_id}` | Delete a chat session |

### Job Finder

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/job-searches` | Create a saved search |
| GET | `/job-searches` | List saved searches |
| GET | `/job-searches/{search_id}` | Retrieve a search |
| PATCH | `/job-searches/{search_id}` | Update a search |
| DELETE | `/job-searches/{search_id}` | Delete a search |
| POST | `/job-searches/{search_id}/run` | Run scraping immediately |
| GET | `/job-searches/{search_id}/listings` | List results for a search |
| GET | `/job-searches/listings/all` | Browse and filter all listings |
| GET | `/job-searches/listings/{listing_id}` | Retrieve an individual listing |

For exact request schemas and response models, use the generated Swagger documentation.

---

## Testing

The project includes automated tests for resume workflows, template generation, chatbot behavior, and guardrails.

Run:

```bash
python -m pytest tests/ -q
```

The test suite covers areas including:
- Resume analysis and rewrite workflows.
- Template rendering and formatting.
- Deterministic prompt-injection and crisis checks.
- PII redaction.
- Output safety checks.
- RAG chunking and embedding dimensions.
- Prompt delimiter escaping.
- Citation validation.
- Canary leakage prevention.
- Chat session ownership.
- Rate limiting and crisis handling.
- Credit reservation release after model failures.
- Model usage preservation when calls fail.

For model-dependent evaluation, use the separate evaluation commands described in the Evaluation Framework section.

---

## Deployment Notes

The repository includes `Dockerfile.vercel` and `vercel.json` for deployment configuration.

Important runtime dependencies:
- PostgreSQL must be reachable during application startup.
- `pdflatex` must be installed and available to the process.
- Cloudinary configuration is required for resume preview uploads.
- SMTP must be configured for production OTP email delivery.
- pgvector is required for the career assistant's RAG functionality.
- Gemini credentials are required for AI workflows and model-based evaluations.

The compiled resume PDF is stored in PostgreSQL, which avoids depending on an ephemeral local filesystem for generated document downloads.

---

## Engineering Decisions

A few implementation choices are particularly important to the design:

1. **Separate AI responsibilities:** analysis, Deep Match, rewriting, classification, and answer generation have distinct prompts and output contracts.
2. **LangGraph orchestration:** resume workflows use explicit graph state and nodes instead of a monolithic prompt.
3. **Structured outputs:** Pydantic models provide machine-readable AI results.
4. **Template integrity:** the LLM rewrites content while Python controls the final LaTeX structure.
5. **Layered guardrails:** deterministic checks run before model calls, with model classification and output validation adding further checks.
6. **RAG source validation:** returned citations are restricted to chunks actually retrieved by the application.
7. **Offline evaluation:** quality checks are separated into independently runnable suites with explicit pass thresholds.
8. **Durable PDF storage:** generated PDFs are stored in PostgreSQL; previews are stored in Cloudinary.
9. **Transactional credit handling:** operations reserve credits before execution and release reservations when failures occur.
10. **Usage observability:** model usage is tracked separately from account entitlements.
11. **Controlled knowledge ingestion:** the knowledge base is indexed through a CLI workflow rather than a public document-upload route.
12. **Modular job scraping:** a shared scraper base standardizes retries, parsing, rate limits, and normalized listing data.

---

## Documentation

- [Architecture Documentation](docs/architecture.md)
- [Extras and Experimental Modules](extras/README.md)
- [Environment Template](.env.example)
- [API Documentation](http://127.0.0.1:8000/docs)

## Repository

**GitHub:** https://github.com/wVishal007/exam-cv

**Branch documented:** `upgrade-auth`

---

*ExamCV brings resume intelligence, career guidance, retrieval, safety, evaluation, and job discovery into one extensible AI platform.*