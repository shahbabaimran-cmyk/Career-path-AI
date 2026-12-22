# CareerPath AI

CareerPath AI is a career-roadmap platform intended to help students develop
skills that match job-market requirements. The intended architecture and
current implementation boundary are documented in
[`UI/docs/architecture.md`](UI/docs/architecture.md); the original nine-slide
flowchart is in [`UI/docs/`](UI/docs/).

## Current milestone

The Python backend foundation defines validated, version-aware roadmap input
and output schemas and exposes a health endpoint. The schemas can carry optional
market skill requirements, assessment evidence references, resource references,
and roadmap version metadata for future module integration.

The backend now includes an initial, modular agent workflow for Web Development
and ML/AI Engineering: a bounded market-evidence collector, a short technical
assessment, and a supervisor that combines the results into a versioned
roadmap. This is an MVP, not a representative labor-market analysis or
certification system. Roadmap skills come from explicit required skills extracted
from sampled postings; assessment gaps determine priority, and transcript-grounded
YouTube learning modules contribute learning objectives when source material is
authorized.

The market agent combines a bounded sample of public Pakistan listings from
Mustakbil.com with API.SH's Bayt search and optional LangSearch and Apify Google
Search results. Bayt results are searched for Pakistan and recent postings;
up to five full job descriptions are retrieved per career track per refresh.
API.SH documents one credit per call, so the Bayt integration uses at most six
credits per track (one search plus five details). Search-result excerpts are
retained with source URLs and marked unassessed until the full listing is
retrieved; the app displays the requirement text available to it rather than
only counts. The Market Intelligence page focuses on required skills and the
relevant requirement excerpts per posting, plus transcript-derived learning
topics; technology verification, popularity data, and unrelated posting text
are excluded from the roadmap. Demand figures describe only the collected
sample, not the whole Pakistani labor market. Recent YouTube videos are searched
without view- or like-count filters. Caption downloads use the official YouTube
Data API and require OAuth permission to edit captions for each video; the
RapidAPI search credential does not grant that permission. The Learning
Resources page can instead process a user-supplied local media file after the
user confirms they are authorized to use it. FFmpeg extracts mono 16 kHz audio
chunks, and configurable Groq Whisper or optional local Whisper transcription
produces timestamped transcripts. Transcript extraction keeps only learning
claims backed by exact timestamped transcript quotes. No YouTube audio is
downloaded or scraped to bypass access controls.
Transcript text, segments, processing status, and modules are stored locally in
`data/youtube_transcripts.sqlite3` (ignored by Git); uploaded media is removed
from its temporary directory when processing finishes.

The evidence-preserving job dataset is available separately from the existing
roadmap snapshot API. `POST /api/agents/market-dataset/refresh?window_days=90`
collects detailed postings from permitted sources, writes raw descriptions and
normalized skill evidence to a local SQLite database, and refreshes JSON/CSV
exports under `data/market_intelligence/`. Read the latest report and skill
demand using `GET /api/agents/market-dataset/latest`; download the JSON,
posting CSV, skill-demand CSV, and evidence CSV from
`/api/agents/market-dataset/export/{json|jobs|skill-demand|skill-evidence}`.
Evidence classifies skills as mandatory, preferred, or explicit alternatives;
one-of vendor choices are not counted as individually mandatory.
Refreshing this dataset also updates the existing market profiles consumed by
roadmap generation. Those profiles are rebuilt from the persisted dataset after
a backend restart, while preserving in-memory YouTube transcript learning topics
when available. Only skills that map to the existing roadmap taxonomy are passed
to roadmap generation; the complete extracted taxonomy remains in the exports.
API.SH Bayt and Mustakbil are the active job sources when configured/allowed.
LangSearch is the documentation-search adapter, but `LANGSEARCH_API_KEY` must
be present for verification; without it, skills stay `unverified` and are
omitted from the verified-only demand list. Search-result snippets are
reported as exclusions, never counted as full posting evidence.
Mustakbil's robots.txt permits the configured crawler, but its terms of service
could not be confirmed; review them before scaling collection from that source.

### Google OAuth for YouTube captions

Caption downloads use a server-side Google OAuth grant. Create a Google Cloud
OAuth client with application type **Web application**, add this exact
authorized redirect URI, and enable the YouTube Data API:

```text
http://localhost:8000/auth/youtube/callback
```

Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in the ignored local `.env`.
Keep `GOOGLE_REDIRECT_URI` set to the same callback URI. Generate an encryption
key for the local SQLite token store and set it as `YOUTUBE_TOKEN_ENCRYPTION_KEY`:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Start the backend, open
`http://localhost:8000/auth/youtube/authorize` in a browser, and grant the
requested `youtube.force-ssl` permission. Google redirects to the callback;
the callback stores encrypted credentials on the server and returns only a
success status and granted scope. Check
`http://localhost:8000/auth/youtube/status` for authorization status. Access
and refresh tokens are never returned to the frontend. The encryption key must
be kept private and backed up; losing or changing it makes the saved token
unreadable and requires authorization again.

OAuth does not bypass YouTube permissions: the authorized Google account must
be allowed to edit captions for each video being downloaded. A successful OAuth
grant alone does not guarantee that a video's captions are downloadable.

New users choose Web Development or ML/AI Engineering, select a target role,
and take an initial two-question-per-skill competency screen. The result is a
low-confidence estimate used to create the first roadmap; recurring progress
assessments are not implemented. The backend persists the latest 500 assessment
reports in the local `data/agent_state.sqlite3` database so the roadmap survives
server restarts. This file is local state and is excluded from Git.

## Frontend

The React and Vite application lives in `UI/`. To install dependencies and run
it locally:

```powershell
cd UI
npm install
npm run dev
```

Run `npm run build` from `UI/` to create the production build at `UI/dist/`.
Run `npm test` from `UI/` to verify the local roadmap-reset behavior.

### 21st.dev MCP

The workspace MCP configuration connects Copilot to the 21st.dev component
catalog. Create a fresh API key at <https://21st.dev/mcp>, then set it as the
`TWENTY_FIRST_API_KEY` user environment variable in Windows. Restart VS Code
after setting the variable so Copilot can authenticate. The key is referenced
from the ignored local `.mcp.json`; it is not stored in the repository. Review
and approve the server when prompted by Copilot.

### RapidAPI YouTube MCP test

The standalone [`testing_mcp.py`](testing_mcp.py) discovers the tools and
schemas exposed by RapidAPI's `https://mcp.rapidapi.com` endpoint, then runs
five keyword searches sequentially through an isolated LangGraph workflow. The
workflow normalizes returned metadata, deduplicates by video ID, and saves
records to `data/market_intelligence/youtube_ai_roadmaps.json`. It uses
LangChain's current `langchain[mcp]` integration and the `npx mcp-remote` stdio
bridge; it does not modify the existing `.mcp.json` or production modules.

Add a newly generated `RAPIDAPI_API_KEY` and the
`RAPIDAPI_API_HOST=youtube138.p.rapidapi.com` setting to the ignored local
`.env` file. `.env.example` contains placeholders only. With Node.js/npm and
Python dependencies installed, run:

```powershell
python testing_mcp.py
pytest tests/market_intelligence
```

The live script prints tool names, descriptions, input schemas, and a small
sample of returned video records. Offline tests do not contact RapidAPI and can
run without credentials. Never commit `.env` or paste an API key into source
code, command-line arguments, or logs.

### Agent MVP

Start the backend from the repository root and the Vite frontend from `UI/` in
separate terminals:

```powershell
uvicorn app.main:app --reload
cd UI
npm run dev
```

The first visit opens a guided career-choice and skills-check onboarding.
Afterward, the dashboard offers a manual refresh of both Pakistan market
samples and YouTube suggestions. A configurable background job refreshes stale
or missing market snapshots every 24 hours by default. The **Market
Intelligence** page shows required skills extracted from cached posting samples,
their requirement excerpts, and learning topics from authorized transcripts.
The **Learning Resources** page ranks transcript-grounded modules by market
demand and the learner's assessment gaps, displays the source video, and
supports authorized local media uploads. Add `APISH_KEY` to the ignored local `.env` to
enable API.SH's Pakistan Bayt source. The key stays on the backend; do not put it
in frontend configuration or commit it. The API.SH integration uses at most
twelve credits for a refresh of both career tracks. Add `LANGSEARCH_API_KEY` and
`APIFY_API_TOKEN` to `.env` to enable those optional providers. The configured
Apify Google Search actor is capped at $0.50 per actor run; refreshing both
career tracks can start one run per track. Review Apify billing before enabling
the token. **Reset roadmap & retake skills check** clears only this browser's
onboarding, roadmap history, and progress; it leaves shared market snapshots
and saved assessment reports intact. API routes are documented at
`http://127.0.0.1:8000/docs`. `MARKET_MAX_JOB_AGE_DAYS`,
`MARKET_FRESH_DAYS`, `MARKET_REFRESH_INTERVAL_HOURS`, and `CORS_ORIGINS` can
be set in `.env`; freshness values describe the MVP refresh policy, not
universal evidence expiry. RapidAPI YouTube needs `RAPIDAPI_API_KEY` and a
YouTube host. Search discovery is optional and needs a host and HTTPS endpoint
for a RapidAPI search product; if omitted, the permitted Mustakbil scraper is
used and the missing integration is shown in status.

## Requirements

- Python 3.11 or newer (install Python separately; it is not a pip package)
- Node.js/npm for the frontend and optional RapidAPI MCP bridge test
- Git

The supported minimum is a provisional project choice. Check dependency support
before adopting a newer Python release for team development.

The requirements include LangChain, its community and Groq integrations,
LangGraph, the Groq SDK, `python-dotenv`, `python-multipart` for media uploads,
`imageio-ffmpeg` for FFmpeg-backed audio conversion, Google OAuth libraries,
and `cryptography` for encrypted OAuth token storage. Set `GROQ_API_KEY` for
Whisper and transcript-grounded module extraction; set
`TRANSCRIPTION_PROVIDER=local-whisper` only when the optional `openai-whisper`
package is installed. Offline tests do not require provider credentials or
download YouTube media.

## Local setup (Windows PowerShell)

```powershell
git clone <your-GitHub-repository-url>
cd CareerPath-AI
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
pytest
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/health` for the health response and
`http://127.0.0.1:8000/docs` for the API documentation. No `.env` file or paid
API is required for the offline tests. Live caption download requires an
authorized YouTube OAuth token; audio transcription and module extraction
require a configured provider. Never commit a real `.env` file or API key.

If PowerShell blocks virtual-environment activation, use the environment's
Python executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

## Team workflow

Work on a focused feature branch and open a pull request; do not commit `.env`,
`.venv/`, credentials, or generated files.

```powershell
git switch -c feature/short-description
git add app tests UI README.md requirements.txt .gitignore .env.example
git commit -m "Describe the change"
git push -u origin feature/short-description
```

- **Shahbaz:** Roadmap Generator logic and future market-intelligence work.
- **Yasir:** Validation, tests, and output-quality checks.
- **Hasnain:** Backend API, frontend integration, and application integration.

Coordinate shared contract changes in a pull request before connecting modules.

## Project layout

```text
app/
  main.py                 FastAPI application and health endpoint
  agent_api.py            Market refresh, assessment, and roadmap API routes
  agent_schemas.py        Shared agent request/response contracts
  roadmap/
    schemas.py            Validated roadmap contracts
agents/
  market_intelligence.py  Job, documentation, GitHub, and video collection
  assessment.py           Onboarding quiz and durable local report store
  supervisor.py           Assessment and market-to-roadmap coordination
services/
  market/
    pakistan_jobs.py      Bounded Mustakbil scraper honoring robots.txt
    cache.py              Cached market snapshots and manual refresh
    scheduler.py          Configurable scheduled market refresh
    web_search.py         Optional RapidAPI job-link discovery
    apish_jobs.py         API.SH Bayt Pakistan job search and bounded details
    langsearch.py         Optional source-text web search
    apify_jobs.py         Capped Apify Google Search job discovery
    market_dataset.py    Persistent, evidence-backed job and skill dataset
    youtube.py            Recent YouTube learning-video search
    youtube_captions.py   Owner-authorized YouTube Data API captions
    audio_extraction.py   Authorized local media to Whisper-ready audio chunks
    whisper_transcription.py Groq or optional local Whisper transcription
    transcript_extraction.py Evidence-grounded learning-module extraction
    transcript_store.py  Persistent transcripts and learning modules
    youtube_transcripts.py Caption-first pipeline orchestration
tests/
  test_roadmap_schemas.py Offline schema tests
UI/
  index.html              Vite application entry point
  package.json            Frontend scripts and dependencies
  package-lock.json       Locked frontend dependencies
  src/                    React application
  docs/
    architecture.md      Flowchart summary, scope, and open decisions
    CareerPath_AI_Flowchart_Black_Organized_Features.pptx
  vite.config.js           Vite configuration
  node_modules/            Installed frontend dependencies (ignored by Git)
  dist/                    Production build output (ignored by Git)
requirements.txt
.env.example
.gitignore
```

## Contract quick example

```python
from app.roadmap.schemas import RoadmapGenerationInput

request = RoadmapGenerationInput.model_validate(
    {
        "career_goal": "Data Analyst",
        "current_skills": ["Excel", "SQL"],
        "current_skill_level": "beginner",
        "available_study_minutes_per_day": 60,
    }
)
```

Market context is optional in this foundation. When supplied, it includes a
market snapshot identifier and required skills with stable identifiers and
levels. The output contract includes ordered phases, topic/skill details,
prerequisites, estimated durations, portfolio tasks, resource references, and
roadmap-version provenance.

## Video agent setup and run

1. Copy `.env.example` to `.env`. Set `GROQ_API_KEY` (extraction and Whisper) and `RAPIDAPI_API_KEY` (search).
2. `py -3 -m venv .venv` then `.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt`
3. `.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload`
4. In `UI`: `npm install` then `npm run dev`
5. Open Market Intelligence and click **Run video agent**, then generate a roadmap.

The agent reads public captions through an unofficial library. Audio download (FFmpeg + Whisper) runs only when you confirm permission. If YouTube blocks the connection, the agent stops and reports it.

## Transcription statuses

Order of sources: owner-authorized captions, public captions, then audio (FFmpeg + Groq Whisper, only with
permission and only when a video has no captions). Statuses: `ip_blocked`, `captions_disabled`,
`no_transcript`, `network_error`, `unavailable`, `failed`. A failed video is skipped and the next of up to
8 candidates is tried until 3 have transcripts. After a block, public captions are not requested for 15 minutes.

Check every stage on your machine: `python check_pipeline.py`
