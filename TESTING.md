# Testing report (22 December 2026)

Real runs on the development machine (`python check_pipeline.py`):

| Stage | Result |
| --- | --- |
| FFmpeg chunking of a real speech sample | PASS |
| YouTube public captions | FAIL: no network access to YouTube (reported as network_error) |
| Groq Whisper | FAIL: no network access to Groq |
| Transcript storage and skill extraction | Not reached |

Automated tests with simulated YouTube and extraction responses: 163 backend tests passed, including each
failure status, skipping a failed video and passing a transcript to extraction.
Frontend (unchanged since last run): 5 tests passed and the build succeeded.

**Not verified:** a complete live run from YouTube or audio through Groq to the roadmap.
