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

This is not yet a recommendation engine. The repository does not invent job
requirements or return a static roadmap as if it were market-aligned. Agree on a
pilot career goal, a market source/skill catalogue, and duration-estimation
rules before implementing roadmap generation.

## Frontend

The React and Vite application lives in `UI/`. To install dependencies and run
it locally:

```powershell
cd UI
npm install
npm run dev
```

Run `npm run build` from `UI/` to create the production build at `UI/dist/`.

## Requirements

- Python 3.11 or newer (install Python separately; it is not a pip package)
- Git

The supported minimum is a provisional project choice. Check dependency support
before adopting a newer Python release for team development.

The requirements include LangChain, its community and Groq integrations,
LangGraph, the Groq SDK, and `python-dotenv` to prepare for the architecture's
future AI workflow. These integrations are not used by the current schema
foundation; no provider calls or API key are needed to run its offline tests.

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
API is required for the offline schema tests. `GROQ_API_KEY` in `.env.example`
is a placeholder for a future Groq integration; no key is needed or read by the
current schema foundation. Never commit a real `.env` file or API key.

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
  roadmap/
    schemas.py            Validated roadmap contracts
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
