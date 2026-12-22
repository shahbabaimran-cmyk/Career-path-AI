# Agent modules

This package contains the three agent modules:

- `assessment.py` provides the onboarding competency check.
- `market_intelligence.py` combines Pakistan job data with technical-source checks.
- `supervisor.py` combines assessment and market evidence to build a roadmap.

Search/video adapters and supporting scraper, cache, and scheduler code live in
`services/market/`.
Shared request and response contracts remain in `app/`.
