# BookMind — AI Reading Companion

**Turn every book into a conversation.**

BookMind turns a PDF or EPUB into a personalized, multilingual, interactive learning experience:
ask questions grounded in the book's own passages (with citations), listen to chapter narration
or a two-host podcast, train memory with AI quizzes and spaced-repetition flashcards, follow an
adaptive reading plan, explore a knowledge map of the book's ideas, and translate any passage
into Indian languages — all powered by **Sarvam AI**.

[![Live Demo](https://img.shields.io/badge/Live-Demo-2ea44f?style=for-the-badge)](https://bookmind-six.vercel.app)
[![Sarvam Year-End Hackathon](https://img.shields.io/badge/Sarvam-Year--End%20Hackathon%202026-C96F4A?style=for-the-badge)](https://www.sarvam.ai/year-end-hackathon)
[![Track](https://img.shields.io/badge/Track-Read%20More%20Books-1B2A4A?style=for-the-badge)](#hackathon)
[![Backend](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](#tech-stack)
[![Frontend](https://img.shields.io/badge/React%20%2B%20TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black)](#tech-stack)
[![Database](https://img.shields.io/badge/Supabase%20PostgreSQL-3ECF8E?style=flat-square&logo=postgresql&logoColor=black)](#tech-stack)

**▶ Live application: https://bookmind-six.vercel.app** — works on any device, no install needed.
**📦 Source code: https://github.com/NISHANTKHARGA/BookMind**

## Screenshots

Real captures from the production deployment (https://bookmind-six.vercel.app), taken during end-to-end verification with a demo account:

**🎬 [Watch the 2-minute demo video](docs/demo.mp4)** — landing tour, login, library, reader with AI passage actions, cited chat, quizzes, flashcards, Bulbul audiobook generation, and analytics, with voiceover.

[![Watch the BookMind demo](docs/screenshots/landing.png)](docs/demo.mp4)

**Landing page**
![BookMind landing page](docs/screenshots/landing.png)

**Dashboard** — streaks, reading time and due reviews computed from real sessions
![BookMind dashboard](docs/screenshots/dashboard.png)

**Library** — uploaded PDFs with live processing status (chunked uploads for large files)
![BookMind library](docs/screenshots/library.png)

**Reader** — serif reading view with contents, bookmarks, notes, and selection actions (explain / simplify / translate / highlight)
![BookMind reader](docs/screenshots/reader.png)

**AI chat** — grounded Sarvam 105B answer with a real passage citation
![BookMind AI chat with citation](docs/screenshots/chat.png)

---

## Contents

- [Screenshots](#screenshots)
- [Why BookMind](#why-bookmind)
- [Live demo — judge's 5-minute checklist](#live-demo--judges-5-minute-checklist)
- [Features by page](#features-by-page)
- [Sarvam AI integration](#sarvam-ai-integration)
- [Architecture](#architecture)
- [Serverless resilience design](#serverless-resilience-design)
- [Tech stack](#tech-stack)
- [Database schema](#database-schema)
- [API overview](#api-overview)
- [Repository structure](#repository-structure)
- [Run locally](#run-locally)
- [Deployment](#deployment)
- [Verification performed](#verification-performed)
- [Design system](#design-system)
- [Known limitations & roadmap](#known-limitations--roadmap)
- [Hackathon](#hackathon)

---

## Why BookMind

Reading a book end-to-end is hard to finish and harder to remember. Readers lose context,
forget key ideas within days, and — for readers in Indian languages — rarely get quality
spoken or translated versions of what they read.

BookMind closes that loop around a single uploaded book:

1. **Understand** — grounded AI answers that only use the book's passages, each with chapter/page citations. The system never invents page numbers.
2. **Remember** — quizzes find weak concepts; flashcards resurface them with SM-2 spaced repetition.
3. **Listen** — chapter narration and podcasts in 11 Indian languages.
4. **Persist** — reading plans, streaks and analytics computed from real sessions, not vanity metrics.

## Live demo — judge's 5-minute checklist

Open **https://bookmind-six.vercel.app** and try, in order:

1. **Create account** (`/register`) — takes 20 seconds.
2. **Library → Upload book** — upload any PDF/EPUB (try a long one: files over 4 MB upload in chunks automatically). Processing status shows chapters being prepared.
3. **Read** — open the book, pick a chapter, select any passage with the mouse: **Explain / Simplify / Translate / Highlight** actions appear. Notes save to the sidebar.
4. **Ask the book** (`/chat`) — ask *"Summarise the main argument"* and check the citations under the answer.
5. **Quiz me** (`/quiz`) — generate questions for a chapter, answer, submit; explanations and weak concepts appear.
6. **Flashcards** (`/flashcards`) — generate cards, flip, grade yourself (Again/Hard/Good/Easy); due dates update via SM-2.
7. **Audiobooks** (`/audiobooks`) — generate chapter narration or a two-host podcast and press play.
8. **Voice** (`/voice`) — record or upload a short spoken question; get a transcribed, cited answer.
9. **Planner + Analytics** — generate a plan from your pace; analytics chart your real minutes.
10. **Translation** (`/translate`) — translate any text between English and 10 Indian languages.

> Tip: large books take a moment on first load (cold start on the free tier). The library page shows live processing stages while embeddings are computed.

## Features by page

| Page | Route | What it does |
|---|---|---|
| Home | `/` | Editorial landing page with feature tour |
| Login / Register / Forgot / Reset | `/login` … | JWT auth (bcrypt-hashed passwords, no plaintext), password reset flow |
| Dashboard | `/dashboard` | Streak, minutes, pages, due cards, continue-reading |
| Library | `/library` | Upload (single + chunked), search/filter/favorites, live processing status |
| Book detail | `/books/:id` | Chapters list, highlights, notes, quick actions, reprocess/delete |
| Reader | `/read/:bookId/:chapterId` | Serif reading view, font sizing, bookmarks, selection actions (explain/simplify/translate/highlight), notes, sessions + progress tracking |
| AI Chat | `/chat` | RAG Q&A with inline citations and separate "additional context" labelling, conversation history |
| Planner | `/planner` | Pace-based schedules with milestones and daily tick-off |
| Audiobooks | `/audiobooks` | Bulbul TTS chapter/summary narration + two-host podcasts, persistent playback positions, cached synthesis |
| Voice | `/voice` | Saaras speech-to-text → grounded spoken answers |
| Translation | `/translate` | Mayura translation with language auto-detect, style modes, long-text chunking |
| Quizzes | `/quiz` | MCQ generation from passages, scoring, explanations, weak-concept detection, attempt history |
| Flashcards | `/flashcards` | Generation, SM-2 review scheduling, revision dashboard (due counts, lapses, honest retention indicator) |
| Knowledge Map | `/knowledge` | AI-extracted concepts + relationships rendered as an interactive SVG graph |
| Analytics | `/analytics` | Overview, 30-day reading chart (Recharts), streaks, per-book progress, weak concepts — all from stored activity |
| Notifications | `/notifications` | Reminders, revision dues, streak alerts |
| Settings | `/settings` | Profile, language, daily goal, reading preferences |

## Sarvam AI integration

All AI features call **real Sarvam APIs** through a provider abstraction (`backend/app/services/ai/`).
A clearly-labelled mock provider exists only for local development without a key — every mock
response is flagged `is_mock=true` and tagged `[MOCK]` in the UI, never passed off as real output.

| Sarvam product | Model / endpoint | Used for |
|---|---|---|
| Sarvam 105B (Token Factory) | `sarvam-105b` · `POST /v2/chat/completions` | Grounded book chat, passage explanations, quiz/flashcard/knowledge generation, podcast scripts, summaries |
| EmbeddingGemma-2 | `embeddinggemma-2` · `POST /v2/embeddings` (768-dim) | Chunk embeddings for pgvector RAG retrieval (with the model's required task prefixes) |
| Bulbul | `bulbul:v4-flash` · `POST /text-to-speech` | Chapter/summary narration, podcast voices (4 English voices, 11 languages) |
| Saaras | `saaras:v4` · `POST /speech-to-text` | Voice questions (transcribe/translate modes) |
| Mayura | `mayura:v1` · `POST /translate` | Passage translation in the reader + translation studio |
| Document AI | `POST /doc-ai/v1/job/parse` | Implemented in the Sarvam provider (`parse_document`); the default pipeline uses local PDF/EPUB extraction for speed and cost, so Document AI is available but not on the hot path |

Auth for every endpoint is the `api-subscription-key` header. The provider layer
(`AIProvider` ABC → `SarvamProvider` / `MockProvider` factory) means swapping providers
never touches routers or business logic.

## Architecture

```mermaid
flowchart TB
    subgraph Client["Any device"]
        WEB["React + Vite + TypeScript SPA<br/>20 pages · Tailwind · Framer Motion · Recharts"]
    end

    subgraph Vercel["Vercel — single deployment"]
        CDN["Static frontend (frontend/dist)"]
        FN["Python serverless function<br/>api/index.py → FastAPI app"]
    end

    subgraph Supabase["Supabase"]
        PG[("PostgreSQL 17 + pgvector<br/>26 tables · HNSW index")]
        STORE[("Storage buckets<br/>book-uploads · audio-files")]
    end

    SARVAM["Sarvam AI APIs<br/>105B chat · EmbeddingGemma-2 · Bulbul · Saaras · Mayura"]

    WEB --> CDN
    WEB -->|"REST + JWT<br/>same-origin /api/*"| FN
    FN -->|"asyncpg via pooler"| PG
    FN <-->|"upload / download<br/>sb:// paths"| STORE
    FN -->|"api-subscription-key"| SARVAM
```

**Request flow — asking the book a question:**
1. Question is embedded with EmbeddingGemma-2 (`task: search result | query: …` prefix).
2. pgvector cosine search over the book's chunks (owner-scoped), HNSW index; keyword fallback if vectors are unavailable.
3. Top passages are numbered into a context block with real chapter/page references.
4. Sarvam 105B answers **only** from that context, citing `[n]` markers; anything beyond the book is split out and labelled *"additional context (not from the book)"*.
5. Citations are mapped back to stored passages and rendered under the answer. If nothing relevant is retrieved, the model says so instead of inventing an answer.

## Serverless resilience design

The deployment is a single Vercel project (static frontend + one Python function), so the
pipeline was redesigned around serverless constraints — this is what makes long books work:

- **Chunked uploads** — files > 4 MB are split client-side into 3.5 MB parts, stored individually, then assembled (bypasses the platform body limit).
- **Persistent storage** — uploads and generated audio live in Supabase Storage (`sb://bucket/key` paths in the DB), never on ephemeral `/tmp` alone.
- **Sliced processing** — extraction runs once; embedding proceeds in slices of 250 chunks (parallel batches of 50, 4 concurrent) driven by frontend polling (`POST /books/{id}/process-next`). A function timeout mid-book simply resumes on the next poll.
- **Savepoint-guarded retrieval** — vector/keyword searches run inside SAVEPOINTs, so a retrieval failure can never poison the caller's transaction (a real bug we caught and fixed during testing).
- **Warm DB pool** — pooled asyncpg connections with pre-ping + recycle and a 20 s connect timeout, instead of a fresh TLS handshake per request.
- **Honest degradation** — if embeddings are unavailable, books still become ready and chat falls back to keyword grounding; unexpected errors return retryable JSON 503s with CORS headers.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, React Router, Framer Motion, Recharts, Lucide |
| Backend | FastAPI, SQLAlchemy 2.0 (async), Pydantic v2, Alembic, Uvicorn |
| Database | Supabase PostgreSQL 17 + pgvector (768-dim, HNSW), Supabase Storage |
| AI | Sarvam 105B, EmbeddingGemma-2, Bulbul, Saaras, Mayura (via `sarvamai` SDK + raw httpx for embeddings) |
| Documents | pypdf, EbookLib + BeautifulSoup, sentence-aware chunking (1,200 chars, 200 overlap) |
| Auth | bcrypt password hashing, JWT bearer tokens (`python-jose`) |
| Hosting | Vercel (frontend + serverless API), Supabase (DB + storage) |

## Database schema

26 tables (`backend/app/models/`): `users`, `user_preferences`, `password_reset_tokens`,
`books`, `book_chapters`, `document_chunks` (pgvector), `bookmarks`, `highlights`, `notes`,
`reading_sessions`, `reading_progress`, `reading_plans`, `reading_plan_items`,
`chat_conversations`, `chat_messages`, `audio_files`, `audio_progress`, `quizzes`,
`quiz_questions`, `quiz_attempts`, `quiz_answers`, `flashcards`, `flashcard_reviews` (SM-2),
`knowledge_concepts`, `knowledge_relationships`, `notifications`, `activity_events`.
Every user-owned row is scoped by `user_id`; ownership is verified on every endpoint.

## API overview

Base URL: same origin in production (`/api/...`), `http://localhost:8000` locally. OpenAPI docs at `/docs`.

| Group | Highlights |
|---|---|
| Auth | `POST /api/auth/register`, `POST /login`, `GET /me`, password forgot/reset |
| Books | `POST /api/books` (single) · chunked: `POST /uploads/init`, `/{id}/parts/{i}`, `/{id}/finalize` · `POST /{id}/process-next` · chapters, bookmarks, highlights, notes, reprocess |
| Reading | sessions start/end/active, progress read/write |
| Planner | `POST /generate`, list/detail, complete day items |
| Chat | `POST /ask` (RAG + citations), conversations CRUD, `POST /explain` |
| Audio | `POST /generate`, `POST /podcast`, `GET /files/{id}` (stream), progress, `POST /voice-ask` |
| Quizzes | `POST /generate`, `GET /{id}`, `POST /{id}/submit`, attempts history |
| Flashcards | `POST /generate`, `POST /review` (SM-2), `GET /due`, `GET /dashboard` |
| Knowledge | `POST /books/{id}/generate`, `GET /books/{id}` graph |
| Analytics | `/overview`, `/reading-time`, `/streak`, `/weak-concepts`, `/books-progress` |
| Misc | `POST /api/translate`, `GET /api/translate/languages`, notifications CRUD |

## Repository structure

```
.
├── api/
│   └── index.py                 # Vercel serverless entrypoint (imports backend app)
├── backend/
│   ├── app/
│   │   ├── api/routers/         # 13 routers: auth, users, books, reading, planner,
│   │   │                        #   chat, audio, flashcards(+quizzes), knowledge,
│   │   │                        #   analytics, notifications, translation
│   │   ├── core/                # security (bcrypt + JWT), exceptions
│   │   ├── models/              # 26 SQLAlchemy models
│   │   ├── schemas/             # Pydantic request/response models
│   │   └── services/
│   │       ├── ai/              # AIProvider ABC, SarvamProvider (real), MockProvider (labelled)
│   │       ├── rag.py           # vector+keyword retrieval, grounded answering, citations
│   │       ├── documents.py     # PDF/EPUB extraction, chaptering, chunking, sliced pipeline
│   │       └── storage.py       # Supabase Storage (sb:// paths, local fallback)
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── pages/               # 20 route pages + auth pages
│       ├── components/          # Layout (9-section sidebar), UI primitives
│       ├── context/             # AuthContext
│       └── lib/                 # API client, utils
├── vercel.json                  # build, SPA rewrites, 60 s function config
├── requirements.txt             # Python deps for the Vercel function
└── .env.example                 # configuration template
```

## Run locally

**Prerequisites:** Python 3.11+, Node 18+, a Supabase project (Postgres + pgvector + Storage buckets `book-uploads`, `audio-files`), and a Sarvam API key (https://indus.sarvam.ai/key-management). Without a Sarvam key the app still runs — AI responses are labelled `[MOCK]`.

**1 · Configure** — copy `.env.example` to `.env` and fill in:

| Variable | Meaning |
|---|---|
| `SARVAM_API_KEY` | Sarvam API key (`api-subscription-key` header) |
| `SUPABASE_URL` / `SUPABASE_KEY` | Project URL + service-role key (Settings → API) |
| `DATABASE_URL` | Postgres connection string — use the **pooler** host (`aws-1-<region>.pooler.supabase.com:5432`, user `postgres.<project-ref>`) from Settings → Database → Connect |
| `JWT_SECRET` | Long random secret for signing tokens |
| `UPLOAD_DIR` / `AUDIO_DIR` | Local storage dirs (set to `/tmp/...` on Vercel) |
| `BOOKMIND_SYNC_PROCESSING=1` | Serverless mode: process uploads in request slices instead of background tasks |

**2 · Backend**

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows; source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```

Tables are created on startup (`create_all`); enable pgvector once in the Supabase SQL editor: `CREATE EXTENSION IF NOT EXISTS vector;`. API docs: http://localhost:8000/docs · Health: http://localhost:8000/health

**3 · Frontend**

```bash
cd frontend
npm install
npm run dev                    # http://localhost:5173
```

The frontend talks to `http://localhost:8000` in dev and same-origin in production builds.

## Deployment

One Vercel project serves everything (project root = repo root):

- **Build:** `npm --prefix frontend install && npm --prefix frontend run build` → `frontend/dist`
- **API:** `api/index.py` exposes the FastAPI app as a Python serverless function (60 s, 1 GB); `/api/*` rewrites to it, all other routes fall back to `index.html` (SPA).
- **Env vars (Production):** `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_KEY`, `SARVAM_API_KEY`, `JWT_SECRET`, `UPLOAD_DIR=/tmp/bookmind/uploads`, `AUDIO_DIR=/tmp/bookmind/audio`, `BOOKMIND_SYNC_PROCESSING=1`.
- **Database:** Supabase Postgres via the session pooler (port 5432) + Storage buckets `book-uploads` and `audio-files` (private).

## Verification performed

Everything below was executed against the real stack (not mocked) during development:

- ✅ 69 API routes registered; OpenAPI generation succeeds; unauthenticated calls return 401.
- ✅ Supabase connected; 27 public tables created; `embedding vector(768)` column + HNSW index applied.
- ✅ Live production E2E: health `database: connected`, register → 201, books list OK.
- ✅ **Long-PDF live test:** 5.89 MB / 60-page PDF via chunked upload → assembled in Storage → extracted (6 chapters) → embedded → chat answer with citations, `is_mock: false`.
- ✅ Chat-truthfulness checks: answers cite real passages; unrelated questions return "not covered" instead of invented content (including the savepoint fix that this testing uncovered).
- ✅ Frontend production build passes; local dev servers verified on ports 5173/8000.

## Design system

Editorial "warm library" aesthetic (inspired by, not copied from, literary reading-app designs):
**Fraunces** serif display headings + **Inter** UI text, warm ivory (`#FAF6EF`) background,
deep navy ink (`#1B2A4A`), terracotta clay accents (`#C96F4A`), soft parchment cards,
rounded-full actions, and gentle Framer Motion reveals. Chat answers, mock badges and
audio players follow the same system across all device sizes.

## Known limitations & roadmap

- **Extraction slice:** initial text extraction runs in one request; extremely large/scanned PDFs (thousands of pages) may exceed the 60 s function cap there — embedding and everything after it already slice safely. Roadmap: per-range page extraction.
- **Free-tier cold starts:** first request after idle can take ~30 s while the Python function + DB pool warm up.
- **Audio cache:** generated audio persists in Supabase Storage; local-disk fallback is used only when Storage is unconfigured.
- **Document AI** is implemented in the provider layer but not yet on the default path (local extraction is faster/cheaper for text PDFs); scanned-image PDFs are the planned use.
- Roadmap: highlights sync in reader, EPUB cover extraction, plan rescheduling when behind, community reading rooms.

## Hackathon

Built solo for the **Sarvam AI Year-End Hackathon** (Dec 25–30, 2026), track **“Read More Books”**.
Live app: https://bookmind-six.vercel.app · Repository: https://github.com/NISHANTKHARGA/BookMind

**Author:** Nishant Kumar Kharga

## License

MIT — see [LICENSE](LICENSE).

