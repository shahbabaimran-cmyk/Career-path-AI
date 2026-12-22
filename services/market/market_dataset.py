"""Evidence-preserving Pakistan job collection, skill extraction, and exports."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, TypedDict
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from uuid import uuid4

from app.agent_schemas import CareerTrack
from services.market.apish_jobs import search_pakistan_job_results
from services.market.apify_jobs import search_pakistan_job_results as search_apify_jobs
from services.market.langsearch import (
    search_pakistan_job_results as search_langsearch_jobs,
    search_skill_documentation,
)
from services.market.pakistan_jobs import (
    PakistanJobSourceError,
    scrape_pakistan_jobs,
)
from services.market.web_search import search_pakistan_job_urls


MAX_TOTAL_JOBS = 300
DEFAULT_WINDOW_DAYS = 90
MAX_DOC_URL_CHECKS = 3
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class SkillSpec(TypedDict):
    id: str
    name: str
    category: str
    terms: tuple[str, ...]


SKILLS: dict[CareerTrack, tuple[SkillSpec, ...]] = {
    CareerTrack.WEB_DEVELOPMENT: (
        {"id": "html", "name": "HTML", "category": "language", "terms": ("html5", "html")},
        {"id": "css", "name": "CSS", "category": "language", "terms": ("css3", "css")},
        {"id": "javascript", "name": "JavaScript", "category": "language", "terms": ("javascript",)},
        {"id": "typescript", "name": "TypeScript", "category": "language", "terms": ("typescript",)},
        {"id": "react", "name": "React", "category": "framework", "terms": ("react.js", "reactjs", "react")},
        {"id": "nextjs", "name": "Next.js", "category": "framework", "terms": ("next.js", "nextjs")},
        {"id": "angular", "name": "Angular", "category": "framework", "terms": ("angular",)},
        {"id": "vuejs", "name": "Vue.js", "category": "framework", "terms": ("vue.js", "vuejs")},
        {"id": "nodejs", "name": "Node.js", "category": "runtime", "terms": ("node.js", "nodejs")},
        {"id": "expressjs", "name": "Express.js", "category": "framework", "terms": ("express.js", "expressjs", "express")},
        {"id": "python", "name": "Python", "category": "language", "terms": ("python",)},
        {"id": "django", "name": "Django", "category": "framework", "terms": ("django",)},
        {"id": "flask", "name": "Flask", "category": "framework", "terms": ("flask",)},
        {"id": "fastapi", "name": "FastAPI", "category": "framework", "terms": ("fastapi",)},
        {"id": "php", "name": "PHP", "category": "language", "terms": ("php",)},
        {"id": "laravel", "name": "Laravel", "category": "framework", "terms": ("laravel",)},
        {"id": "sql", "name": "SQL", "category": "database", "terms": ("sql",)},
        {"id": "postgresql", "name": "PostgreSQL", "category": "database", "terms": ("postgresql", "postgres")},
        {"id": "mysql", "name": "MySQL", "category": "database", "terms": ("mysql",)},
        {"id": "mongodb", "name": "MongoDB", "category": "database", "terms": ("mongodb", "mongo db")},
        {"id": "rest-apis", "name": "REST APIs", "category": "engineering_concept", "terms": ("restful api", "rest api", "rest apis")},
        {"id": "git", "name": "Git", "category": "version_control", "terms": ("git",)},
        {"id": "docker", "name": "Docker", "category": "deployment", "terms": ("docker",)},
        {"id": "playwright", "name": "Playwright", "category": "testing_tool", "terms": ("playwright",)},
        {"id": "jest", "name": "Jest", "category": "testing_tool", "terms": ("jest",)},
        {"id": "aws", "name": "AWS", "category": "cloud", "terms": ("amazon web services", "aws")},
        {"id": "azure", "name": "Azure", "category": "cloud", "terms": ("microsoft azure", "azure")},
        {"id": "gcp", "name": "Google Cloud", "category": "cloud", "terms": ("google cloud platform", "google cloud", "gcp")},
        {"id": "ci-cd", "name": "CI/CD", "category": "deployment", "terms": ("ci/cd", "continuous integration", "continuous deployment")},
        {"id": "kubernetes", "name": "Kubernetes", "category": "deployment", "terms": ("kubernetes", "k8s")},
    ),
    CareerTrack.ML_AI_ENGINEERING: (
        {"id": "python", "name": "Python", "category": "language", "terms": ("python",)},
        {"id": "numpy", "name": "NumPy", "category": "library", "terms": ("numpy",)},
        {"id": "pandas", "name": "Pandas", "category": "library", "terms": ("pandas",)},
        {"id": "sql", "name": "SQL", "category": "database", "terms": ("sql",)},
        {"id": "scikit-learn", "name": "scikit-learn", "category": "library", "terms": ("scikit-learn", "scikit learn", "sklearn")},
        {"id": "pytorch", "name": "PyTorch", "category": "framework", "terms": ("pytorch", "torch")},
        {"id": "tensorflow", "name": "TensorFlow", "category": "framework", "terms": ("tensorflow",)},
        {"id": "machine-learning", "name": "Machine Learning", "category": "engineering_concept", "terms": ("machine learning", "ml engineering", "ml models")},
        {"id": "deep-learning", "name": "Deep Learning", "category": "engineering_concept", "terms": ("deep learning",)},
        {"id": "nlp", "name": "Natural Language Processing", "category": "engineering_concept", "terms": ("natural language processing", "nlp")},
        {"id": "computer-vision", "name": "Computer Vision", "category": "engineering_concept", "terms": ("computer vision", "opencv")},
        {"id": "llms", "name": "Large Language Models", "category": "engineering_concept", "terms": ("large language model", "large language models", "llm", "llms")},
        {"id": "slms", "name": "Small Language Models", "category": "engineering_concept", "terms": ("small language model", "small language models", "slm", "slms")},
        {"id": "rag", "name": "Retrieval-Augmented Generation", "category": "engineering_concept", "terms": ("retrieval augmented generation", "retrieval-augmented generation", "rag")},
        {"id": "vector-databases", "name": "Vector Databases", "category": "database", "terms": ("vector database", "vector databases", "vector db")},
        {"id": "embeddings", "name": "Embeddings", "category": "engineering_concept", "terms": ("embeddings", "embedding models")},
        {"id": "langchain", "name": "LangChain", "category": "framework", "terms": ("langchain",)},
        {"id": "llamaindex", "name": "LlamaIndex", "category": "framework", "terms": ("llamaindex", "llama index")},
        {"id": "hugging-face", "name": "Hugging Face", "category": "platform", "terms": ("hugging face", "huggingface")},
        {"id": "prompt-engineering", "name": "Prompt Engineering", "category": "engineering_concept", "terms": ("prompt engineering",)},
        {"id": "fine-tuning", "name": "Fine-tuning", "category": "engineering_concept", "terms": ("fine-tuning", "fine tuning")},
        {"id": "model-evaluation", "name": "Model Evaluation", "category": "engineering_concept", "terms": ("model evaluation", "model evaluation metrics")},
        {"id": "model-deployment", "name": "AI Model Deployment", "category": "deployment", "terms": ("model deployment", "deploy models", "model serving")},
        {"id": "mlops", "name": "MLOps", "category": "engineering_concept", "terms": ("mlops",)},
        {"id": "mlflow", "name": "MLflow", "category": "tool", "terms": ("mlflow",)},
        {"id": "docker", "name": "Docker", "category": "deployment", "terms": ("docker",)},
        {"id": "rest-apis", "name": "REST APIs", "category": "engineering_concept", "terms": ("restful api", "rest api", "rest apis")},
        {"id": "git", "name": "Git", "category": "version_control", "terms": ("git",)},
        {"id": "aws", "name": "AWS", "category": "cloud", "terms": ("amazon web services", "aws")},
        {"id": "azure", "name": "Azure", "category": "cloud", "terms": ("microsoft azure", "azure")},
        {"id": "gcp", "name": "Google Cloud", "category": "cloud", "terms": ("google cloud platform", "google cloud", "gcp")},
        {"id": "kubernetes", "name": "Kubernetes", "category": "deployment", "terms": ("kubernetes", "k8s")},
    ),
}

_HEADING = re.compile(
    r"\b(?P<label>preferred(?:\s+qualifications?|\s+skills?)?|nice\s+to\s+have|"
    r"required(?:\s+qualifications?|\s+skills?)?|minimum\s+qualifications?|qualifications?|"
    r"technical\s+requirements?|required\s+skills?|skills?\s+required|"
    r"technical\s+skills?|requirements?|responsibilities|what\s+you(?:'ll| will)\s+do|"
    r"what\s+we(?:'re| are)\s+looking\s+for|about\s+(?:the\s+company|us)|"
    r"benefits|what\s+we\s+offer)[ \t]*:?",
    re.IGNORECASE,
)
_PREFERRED = re.compile(
    r"\b(preferred|nice\s+to\s+have|a\s+plus|bonus|desirable|ideally)\b",
    re.IGNORECASE,
)
_NOT_REQUIRED = re.compile(
    r"\b(not\s+required|not\s+essential|optional|not\s+mandatory)\b",
    re.IGNORECASE,
)
_EXPLICIT_REQUIREMENT = re.compile(
    r"\b(required|must\s+have|requirements?|qualifications?|proficien(?:t|cy)\s+in|"
    r"experience\s+(?:with|in)|knowledge\s+of|familiar(?:ity)?\s+with|"
    r"strong\s+(?:skills?|knowledge)|hands-on\s+experience|technical\s+skills?)\b",
    re.IGNORECASE,
)
_WEB_CONTEXT = re.compile(
    r"\b(web\s+(?:applications?|development|platforms?|sites?|products?)|front[- ]?end|"
    r"back[- ]?end|full[- ]?stack|browser[- ]based|user interfaces?|"
    r"client[- ]side|server[- ]side)\b",
    re.IGNORECASE,
)
_ML_CONTEXT = re.compile(
    r"\b(machine learning|deep learning|artificial intelligence|AI/ML|ML/AI|"
    r"ML solutions?|computer vision|natural language processing|large language models?|"
    r"LLMs?|NLP|MLOps|model training|model inference|model deployment)\b",
    re.IGNORECASE,
)
_ML_ENGINEERING_ACTION = re.compile(
    r"\b(train\w*|fine[- ]tun\w*|evaluat\w*|develop\w*|build\w*|deploy\w*|"
    r"serv\w*|retrain\w*|inference)\b",
    re.IGNORECASE,
)
_ML_ENGINEERING_OBJECT = re.compile(
    r"\b(models?|pipelines?|inference|algorithms?|neural networks?|classifiers?|"
    r"detectors?|LLMs?|MLOps|machine learning|deep learning|computer vision|NLP)\b",
    re.IGNORECASE,
)
_CITY_PATTERNS = (
    ("Karachi", re.compile(r"\bkarachi\b", re.IGNORECASE)),
    ("Lahore", re.compile(r"\blahore\b", re.IGNORECASE)),
    ("Islamabad", re.compile(r"\bislamabad\b", re.IGNORECASE)),
    ("Rawalpindi", re.compile(r"\brawalpindi\b", re.IGNORECASE)),
    ("Faisalabad", re.compile(r"\bfaisalabad\b", re.IGNORECASE)),
    ("Peshawar", re.compile(r"\bpeshawar\b", re.IGNORECASE)),
    ("Quetta", re.compile(r"\bquetta\b", re.IGNORECASE)),
    ("Hyderabad", re.compile(r"\bhyderabad\b", re.IGNORECASE)),
    ("Multan", re.compile(r"\bmultan\b", re.IGNORECASE)),
    ("Sialkot", re.compile(r"\bsialkot\b", re.IGNORECASE)),
    ("Gujranwala", re.compile(r"\bgujranwala\b", re.IGNORECASE)),
    ("Remote", re.compile(r"\bremote\b", re.IGNORECASE)),
)
_OFFICIAL_DOC_HOSTS = {
    "angular.dev",
    "aws.amazon.com",
    "cloud.google.com",
    "developer.mozilla.org",
    "dev.mysql.com",
    "docs.docker.com",
    "docs.djangoproject.com",
    "docs.python.org",
    "docs.sqlalchemy.org",
    "docs.tensorflow.org",
    "expressjs.com",
    "fastapi.tiangolo.com",
    "flask.palletsprojects.com",
    "git-scm.com",
    "huggingface.co",
    "keras.io",
    "learn.microsoft.com",
    "mlflow.org",
    "nextjs.org",
    "nodejs.org",
    "numpy.org",
    "pandas.pydata.org",
    "pytorch.org",
    "react.dev",
    "scikit-learn.org",
    "www.mongodb.com",
    "www.postgresql.org",
    "www.typescriptlang.org",
    "www.vuejs.org",
    "www.tensorflow.org",
    "www.php.net",
    "www.laravel.com",
    "www.jestjs.io",
    "playwright.dev",
}


class MarketDatasetError(RuntimeError):
    """The market dataset could not be collected, persisted, or exported."""


def _db_path() -> Path:
    configured = os.getenv("MARKET_DATASET_DB_PATH", "").strip()
    return (
        Path(configured).expanduser()
        if configured
        else Path(__file__).resolve().parents[2]
        / "data"
        / "market_intelligence"
        / "pakistan_market.sqlite3"
    )


def _export_dir() -> Path:
    configured = os.getenv("MARKET_DATASET_EXPORT_DIR", "").strip()
    return (
        Path(configured).expanduser()
        if configured
        else Path(__file__).resolve().parents[2] / "data" / "market_intelligence"
    )


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS market_dataset_runs (
            snapshot_id TEXT PRIMARY KEY,
            collected_at TEXT NOT NULL,
            payload_json TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS market_dataset_jobs (
            snapshot_id TEXT NOT NULL,
            job_id TEXT NOT NULL,
            career_track TEXT NOT NULL,
            source_url TEXT NOT NULL,
            posting_date TEXT,
            raw_description TEXT NOT NULL,
            PRIMARY KEY (snapshot_id, job_id)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS market_dataset_skill_evidence (
            snapshot_id TEXT NOT NULL,
            job_id TEXT NOT NULL,
            career_track TEXT NOT NULL,
            skill_id TEXT NOT NULL,
            requirement_type TEXT NOT NULL,
            original_mention TEXT NOT NULL,
            evidence TEXT NOT NULL
        )
        """
    )
    connection.commit()
    return connection


def _word_pattern(term: str) -> re.Pattern[str]:
    return re.compile(
        r"(?<!\w)" + re.escape(term).replace(r"\ ", r"\s+") + r"(?!\w)",
        re.IGNORECASE,
    )


def validate_taxonomy() -> None:
    for track, skills in SKILLS.items():
        skill_ids = [skill["id"] for skill in skills]
        if len(skill_ids) != len(set(skill_ids)):
            raise MarketDatasetError(f"Duplicate skill IDs in {track.value} taxonomy.")
        alias_owner: dict[str, str] = {}
        for skill in skills:
            for term in skill["terms"]:
                folded = re.sub(r"\s+", " ", term.casefold().strip())
                previous = alias_owner.get(folded)
                if previous is not None and previous != skill["id"]:
                    raise MarketDatasetError(
                        f"Duplicate skill alias '{term}' in {track.value}: "
                        f"{previous} and {skill['id']}."
                    )
                alias_owner[folded] = skill["id"]


def _parse_date(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            parsed = datetime.fromtimestamp(value, tz=UTC)
        else:
            text = str(value).strip()
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                parsed_date = date.fromisoformat(text[:10])
                parsed = datetime.combine(parsed_date, datetime.min.time(), tzinfo=UTC)
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    except (ValueError, OverflowError, OSError):
        return None


def _plain(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _city(value: object) -> str | None:
    text = _plain(value)
    if not text or text.casefold() in {"not specified", "unknown", "n/a"}:
        return None
    for city, pattern in _CITY_PATTERNS:
        if pattern.search(text):
            return city
    if re.search(r"\bpakistan\b|\bpk\b", text, re.IGNORECASE):
        return "Unspecified"
    return None


def _source_allowed(url: str, provider: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").casefold()
    if provider == "Bayt via API.SH":
        return host == "bayt.com" or host.endswith(".bayt.com")
    if provider == "Mustakbil.com":
        return host in {"mustakbil.com", "www.mustakbil.com"}
    return False


def _clean_evidence_sentence(text: str) -> list[str]:
    values = re.split(r"(?<=[.!?])\s+|\n+|(?<=[;•])\s*", text)
    return [value.strip(" \t\r\n•-") for value in values if value.strip(" \t\r\n•-")]


def _requirement_segments(description: str) -> list[tuple[str, str | None]]:
    matches: list[re.Match[str]] = []
    for match in _HEADING.finditer(description):
        prefix = description[:match.start()]
        boundary = max(
            prefix.rfind("\n"),
            prefix.rfind("|"),
            prefix.rfind("•"),
            prefix.rfind("."),
            prefix.rfind("!"),
            prefix.rfind("?"),
        )
        if prefix[boundary + 1:].strip():
            continue
        heading_text = match.group().rstrip()
        next_character = description[match.end():match.end() + 1]
        if not heading_text.endswith(":") and next_character not in {"", "\n"}:
            continue
        matches.append(match)
    segments: list[tuple[str, str | None]] = []
    section_ranges: list[tuple[int, int]] = []
    for index, heading in enumerate(matches):
        label = re.sub(r"\s+", " ", heading.group("label").casefold())
        start = heading.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(description)
        section_ranges.append((start, end))
        if label.startswith(("preferred", "nice")):
            requirement_type = "preferred"
        elif label.startswith(("responsibilities", "what you", "what we", "about", "benefits")):
            requirement_type = None
        else:
            requirement_type = "mandatory"
        if requirement_type:
            segment = description[start:end].strip(" :\n\t-")
            if segment:
                segments.append((segment, requirement_type))

    fallback_parts = _clean_evidence_sentence(description)
    cursor = 0
    for sentence in fallback_parts:
        sentence_start = description.find(sentence, cursor)
        if sentence_start < 0:
            sentence_start = description.find(sentence)
        if sentence_start < 0:
            continue
        cursor = sentence_start + len(sentence)
        if any(
            start < sentence_start + len(sentence) and end > sentence_start
            for start, end in section_ranges
        ):
            continue
        if not _EXPLICIT_REQUIREMENT.search(sentence):
            continue
        if not any(sentence in segment for segment, _ in segments):
            segments.append((sentence, "preferred" if _PREFERRED.search(sentence) else "mandatory"))
    return segments


def _skill_matches_in_sentence(
    track: CareerTrack,
    sentence: str,
) -> list[tuple[SkillSpec, re.Match[str]]]:
    matches: list[tuple[SkillSpec, re.Match[str]]] = []
    for skill in SKILLS[track]:
        for term in sorted(skill["terms"], key=len, reverse=True):
            match = _word_pattern(term).search(sentence)
            if match:
                matches.append((skill, match))
                break
    return sorted(matches, key=lambda item: item[1].start())


def _alternative_skill_ids(
    sentence: str,
    matches: list[tuple[SkillSpec, re.Match[str]]],
) -> set[str]:
    alternatives: set[str] = set()
    one_of = re.search(
        r"\b(?:one\s+of|at\s+least\s+one(?:\s+of)?)\b",
        sentence,
        re.IGNORECASE,
    )
    for index in range(1, len(matches)):
        previous_skill, previous_match = matches[index - 1]
        skill, match = matches[index]
        connector = sentence[previous_match.end():match.start()]
        if re.fullmatch(r"\s*,?\s*or\s*", connector, re.IGNORECASE) or re.fullmatch(
            r"\s*/\s*",
            connector,
        ):
            alternatives.update((previous_skill["id"], skill["id"]))
            list_start = index - 1
            first_list_match = matches[list_start][1]
            prefix = sentence[:first_list_match.start()]
            header_marker = prefix.rfind(":")
            has_choice_header = False
            if header_marker >= 0:
                header_prefix = prefix[:header_marker]
                after_marker = prefix[header_marker + 1:]
                last_sentence_boundary = max(
                    after_marker.rfind("."),
                    after_marker.rfind(";"),
                    after_marker.rfind("!"),
                    after_marker.rfind("?"),
                )
                has_choice_header = (
                    last_sentence_boundary < 0
                    and re.search(
                        r"\b(?:cloud|frameworks?|tools?|tooling|platforms?|providers?)\b",
                        header_prefix,
                        re.IGNORECASE,
                    )
                )
            if (
                one_of is not None
                and one_of.start() < first_list_match.start()
            ) or has_choice_header:
                while list_start > 0:
                    prior_skill, prior_match = matches[list_start - 1]
                    between = sentence[prior_match.end():matches[list_start][1].start()]
                    if not re.fullmatch(r"[\s,]+", between):
                        break
                    alternatives.add(prior_skill["id"])
                    list_start -= 1
                alternatives.update(
                    candidate["id"]
                    for candidate, candidate_match in matches
                    if first_list_match.start() <= candidate_match.start() <= match.start()
                )

    for skill, match in matches:
        if re.match(
            r"\s*(?:/\s*[A-Za-z][\w.+#/-]*)?\s+or\s+"
            r"(?:(?:an?\s+)?(?:equivalent|alternative|similar|comparable)\b|"
            r"(?:[A-Za-z][\w.+#/-]*))",
            sentence[match.end():],
            re.IGNORECASE,
        ):
            alternatives.add(skill["id"])

        opening = sentence.rfind("(", 0, match.start())
        closing = sentence.find(")", match.end())
        if opening >= 0 and closing > match.end():
            parenthetical = sentence[opening + 1:closing]
            preceding_context = sentence[max(0, opening - 80):opening]
            if (
                "," in parenthetical
                and re.search(
                    r"\b(?:tooling|tools?|frameworks?|platforms?|providers?)\b",
                    preceding_context,
                    re.IGNORECASE,
                )
            ):
                alternatives.update(
                    other_skill["id"]
                    for other_skill, other_match in matches
                    if opening < other_match.start() < closing
                )
    return alternatives


def extract_skill_evidence(
    track: CareerTrack,
    description: str,
) -> list[dict[str, str]]:
    """Extract only skills with requirement-section or explicit requirement evidence."""
    if not description.strip():
        return []
    evidence: dict[tuple[str, str, str], dict[str, str]] = {}
    for segment, section_type in _requirement_segments(description):
        for sentence in _clean_evidence_sentence(segment):
            if _NOT_REQUIRED.search(sentence):
                continue
            explicit_requirement = bool(_EXPLICIT_REQUIREMENT.search(sentence))
            if section_type is None and not explicit_requirement:
                continue
            matches = _skill_matches_in_sentence(track, sentence)
            alternative_ids = _alternative_skill_ids(sentence, matches)
            for skill, match in matches:
                requirement_type = (
                    "preferred"
                    if _PREFERRED.search(sentence)
                    else "alternative"
                    if skill["id"] in alternative_ids
                    else section_type or "mandatory"
                )
                mention = sentence[match.start():match.end()]
                key = (skill["id"], requirement_type, sentence)
                evidence[key] = {
                    "skill_id": skill["id"],
                    "skill_name": skill["name"],
                    "category": skill["category"],
                    "original_mention": mention,
                    "requirement_type": requirement_type,
                    "evidence": sentence,
                }
    return list(evidence.values())


def _is_relevant(track: CareerTrack, title: str, description: str) -> bool:
    if len(description.strip()) < 80:
        return False
    if track == CareerTrack.WEB_DEVELOPMENT:
        title_is_technical = bool(
            re.search(r"\b(developer|engineer|programmer|architect)\b", title, re.I)
        )
        return title_is_technical and bool(_WEB_CONTEXT.search(description))
    has_ml_focus = bool(_ML_CONTEXT.search(description))
    has_engineering_work = any(
        _ML_ENGINEERING_ACTION.search(sentence)
        and _ML_ENGINEERING_OBJECT.search(sentence)
        for sentence in _clean_evidence_sentence(description)
    )
    return has_ml_focus and has_engineering_work


def _fingerprint(job: dict[str, Any]) -> str:
    canonical = _canonical_url(str(job["source_url"]))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _canonical_url(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold().removeprefix("www.")
    return f"{host}{parsed.path.rstrip('/')}".casefold()


def _job_candidate(
    track: CareerTrack,
    provider: str,
    raw: dict[str, Any],
    collected_at: datetime,
) -> dict[str, Any]:
    title = _plain(raw.get("title"))
    description = str(raw.get("raw_description") or raw.get("description") or "").strip()
    source_url = _plain(raw.get("url") or raw.get("source_url"))
    company_value = _plain(raw.get("company") or raw.get("company_name"))
    posting_date = _parse_date(
        raw.get("published_at")
        or raw.get("posted_at")
        or raw.get("created_at")
        or raw.get("date_posted")
    )
    skills = extract_skill_evidence(track, description)
    return {
        "job_id": "",
        "job_title": title,
        "company": company_value if company_value.casefold() != "not specified" else None,
        "location": _city(raw.get("location")),
        "career_track": track.value,
        "posting_date": posting_date.isoformat() if posting_date else None,
        "date_status": "undated" if posting_date is None else "dated",
        "source": provider,
        "source_url": source_url,
        "collected_at": collected_at.isoformat(),
        "raw_description": description,
        "skills": skills,
    }


def _official_doc_host(host: str) -> bool:
    normalized = host.casefold().removeprefix("www.")
    return any(
        normalized == domain.removeprefix("www.")
        or normalized.endswith("." + domain.removeprefix("www."))
        for domain in _OFFICIAL_DOC_HOSTS
    )


def _check_doc_url(url: str) -> tuple[bool, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False, "Documentation result is not a valid HTTPS URL."
    request = Request(
        url,
        headers={
            "User-Agent": "CareerPath-AI/0.1",
            "Accept": "text/html,application/xhtml+xml",
            "Range": "bytes=0-2047",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=8) as response:
            response.read(2048)
            status = response.status
    except HTTPError as exc:
        if 300 <= exc.code < 400 and exc.headers.get("Location"):
            return True, "Documentation URL redirected to a reachable page."
        return False, f"Documentation URL returned HTTP {exc.code}."
    except (URLError, TimeoutError, OSError) as exc:
        return False, f"Documentation URL check failed ({type(exc).__name__})."
    if 200 <= status < 400:
        return True, "Documentation URL responded successfully."
    return False, f"Documentation URL returned HTTP {status}."


def verify_skill(skill: dict[str, str], track: CareerTrack) -> dict[str, Any]:
    results, status = search_skill_documentation(skill["name"], track)
    sources: list[dict[str, str | bool]] = []
    for result in results:
        title = _plain(result.get("title"))
        url = _plain(result.get("url"))
        text = _plain(result.get("text"))
        host = (urlparse(url).hostname or "").casefold()
        if not title or not url or not (skill["name"].casefold() in f"{title} {text}".casefold()):
            continue
        reachable, reachability = _check_doc_url(url)
        source_type = "official_documentation" if _official_doc_host(host) else "technical_reference"
        sources.append(
            {
                "title": title,
                "url": url,
                "source_type": source_type,
                "reachable": reachable,
                "explanation": reachability,
            }
        )
        if len(sources) >= MAX_DOC_URL_CHECKS:
            break

    official_sources = [
        source
        for source in sources
        if source["source_type"] == "official_documentation"
        and source["reachable"] is True
    ]
    reachable_sources = [source for source in sources if source["reachable"] is True]
    if official_sources:
        verification_status = "verified"
        explanation = (
            "A live LangSearch result from official technical documentation was "
            "checked and the documentation URL responded successfully."
        )
        primary = official_sources[0]
    elif reachable_sources:
        verification_status = "partially_verified"
        explanation = (
            "Search found a reachable technical reference, but no reachable "
            "official documentation source was confirmed."
        )
        primary = reachable_sources[0]
    elif results:
        verification_status = "needs_manual_review"
        explanation = "Search results did not yield a matching, reachable technical documentation page."
        primary = sources[0] if sources else None
    else:
        verification_status = "unverified"
        explanation = f"No suitable documentation result was confirmed. {status}"
        primary = None

    return {
        "skill_id": skill["id"],
        "name": skill["name"],
        "career_track": track.value,
        "category": skill["category"],
        "verification_status": verification_status,
        "documentation_title": primary["title"] if primary else None,
        "documentation_url": primary["url"] if primary else None,
        "verification_source_type": primary["source_type"] if primary else None,
        "verification_explanation": explanation,
        "documentation_sources": sources,
        "search_status": status,
    }


def _collect_track(
    track: CareerTrack,
    collected_at: datetime,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        bayt_future = pool.submit(search_pakistan_job_results, track)
        langsearch_future = pool.submit(search_langsearch_jobs, track)
        apify_future = pool.submit(search_apify_jobs, track)
        rapidapi_future = pool.submit(search_pakistan_job_urls, track)
        bayt_records, bayt_status = bayt_future.result()
        langsearch_records, langsearch_status = langsearch_future.result()
        apify_records, apify_status = apify_future.result()
        rapidapi_urls, rapidapi_status = rapidapi_future.result()

    source_status = [
        {
            "source": "Bayt via API.SH",
            "status": bayt_status,
            "discovered_count": len(bayt_records),
        },
        {
            "source": "LangSearch",
            "status": langsearch_status,
            "discovered_count": len(langsearch_records),
        },
        {
            "source": "Apify Google Search",
            "status": apify_status,
            "discovered_count": len(apify_records),
        },
        {
            "source": "RapidAPI Mustakbil discovery",
            "status": rapidapi_status,
            "discovered_count": len(rapidapi_urls),
        },
    ]
    exclusions: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    for source_name, records in (
        ("LangSearch", langsearch_records),
        ("Apify Google Search", apify_records),
    ):
        for record in records:
            exclusions.append(
                {
                    "career_track": track.value,
                    "source": source_name,
                    "job_title": _plain(record.get("title")),
                    "source_url": _plain(record.get("url")),
                    "reason": "search_result_excerpt_only",
                }
            )

    for record in bayt_records:
        if record.get("expired") is True:
            exclusions.append(
                {
                    "career_track": track.value,
                    "source": "Bayt via API.SH",
                    "job_title": _plain(record.get("title")),
                    "source_url": _plain(record.get("url")),
                    "reason": "posting_marked_expired",
                }
            )
            continue
        if record.get("detailed") is not True:
            exclusions.append(
                {
                    "career_track": track.value,
                    "source": "Bayt via API.SH",
                    "job_title": _plain(record.get("title")),
                    "source_url": _plain(record.get("url")),
                    "reason": "search_result_excerpt_only",
                }
            )
            continue
        candidates.append(
            _job_candidate(
                track,
                "Bayt via API.SH",
                record,
                collected_at,
            )
        )

    try:
        mustakbil_records, duplicate_count = scrape_pakistan_jobs(
            track.value,
            extra_urls=rapidapi_urls,
        )
        source_status.append(
            {
                "source": "Mustakbil.com",
                "status": f"Fetched {len(mustakbil_records)} permitted public job details; {duplicate_count} source duplicates",
                "discovered_count": len(mustakbil_records),
            }
        )
        for record in mustakbil_records:
            candidates.append(
                _job_candidate(track, "Mustakbil.com", record, collected_at)
            )
    except PakistanJobSourceError as exc:
        source_status.append(
            {
                "source": "Mustakbil.com",
                "status": str(exc),
                "discovered_count": 0,
                "failure": True,
            }
        )

    return candidates, exclusions, source_status


def _demand_for_track(
    track: CareerTrack,
    jobs: list[dict[str, Any]],
    verifications: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    dated_jobs = [
        job
        for job in jobs
        if job["date_status"] == "within_window"
    ]
    total = len({job["job_id"] for job in dated_jobs})
    demand: list[dict[str, Any]] = []
    for skill in SKILLS[track]:
        mandatory_ids: set[str] = set()
        preferred_ids: set[str] = set()
        alternative_ids: set[str] = set()
        all_ids: set[str] = set()
        cities: dict[str, set[str]] = {}
        observed_dates: list[str] = []
        for job in dated_jobs:
            mentions = [
                evidence
                for evidence in job["skills"]
                if evidence["skill_id"] == skill["id"]
            ]
            if not mentions:
                continue
            all_ids.add(job["job_id"])
            city = job["location"] or "Not specified"
            cities.setdefault(city, set()).add(job["job_id"])
            if job["posting_date"]:
                observed_dates.append(job["posting_date"])
            types = {mention["requirement_type"] for mention in mentions}
            if "mandatory" in types:
                mandatory_ids.add(job["job_id"])
            if "preferred" in types:
                preferred_ids.add(job["job_id"])
            if "alternative" in types:
                alternative_ids.add(job["job_id"])

        verification = verifications.get(skill["id"])
        if not all_ids and verification is None:
            continue
        demand.append(
            {
                **skill,
                "career_track": track.value,
                "mandatory_jobs": len(mandatory_ids),
                "preferred_jobs": len(preferred_ids),
                "alternative_jobs": len(alternative_ids),
                "total_jobs": len(all_ids),
                "demand_percent": round(len(all_ids) / total * 100, 2) if total else 0.0,
                "denominator_jobs": total,
                "jobs_by_city": {
                    city: len(job_ids)
                    for city, job_ids in sorted(cities.items())
                },
                "most_recent_date": max(observed_dates) if observed_dates else None,
                "verification": verification or {
                    "verification_status": "unverified",
                    "documentation_title": None,
                    "documentation_url": None,
                    "verification_source_type": None,
                    "verification_explanation": "No job-posting evidence for this skill in this dataset.",
                    "documentation_sources": [],
                },
            }
        )
    demand.sort(key=lambda item: (-item["mandatory_jobs"], -item["total_jobs"], item["name"].casefold()))
    return demand


def _quality_checks(
    jobs: list[dict[str, Any]],
    skills_by_track: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    job_ids = [job["job_id"] for job in jobs]
    duplicate_ids = len(job_ids) - len(set(job_ids))
    missing_urls = sum(not _source_allowed(job["source_url"], job["source"]) for job in jobs)
    empty_descriptions = sum(not job["raw_description"].strip() for job in jobs)
    unsupported_evidence = sum(
        evidence["evidence"] not in job["raw_description"]
        or evidence["original_mention"] not in evidence["evidence"]
        for job in jobs
        for evidence in job["skills"]
    )
    wrong_track_skills = sum(
        evidence["skill_id"]
        not in {skill["id"] for skill in SKILLS[CareerTrack(job["career_track"])]}
        for job in jobs
        for evidence in job["skills"]
    )
    demand_mismatches = 0
    for track_name, skills in skills_by_track.items():
        track_jobs = [
            job
            for job in jobs
            if job["career_track"] == track_name
            and job["date_status"] == "within_window"
        ]
        for skill in skills:
            observed = {
                job["job_id"]
                for job in track_jobs
                if any(
                    evidence["skill_id"] == skill["id"]
                    for evidence in job["skills"]
                )
            }
            if len(observed) != skill["total_jobs"]:
                demand_mismatches += 1

    invalid_doc_urls = sum(
        not source["reachable"]
        for skills in skills_by_track.values()
        for skill in skills
        for source in skill["verification"]["documentation_sources"]
    )
    critical_failures = {
        "duplicate_job_ids": duplicate_ids,
        "missing_or_disallowed_source_urls": missing_urls,
        "empty_job_descriptions": empty_descriptions,
        "skills_without_exact_supporting_evidence": unsupported_evidence,
        "skills_assigned_to_wrong_track": wrong_track_skills,
        "incorrect_demand_calculations": demand_mismatches,
    }
    return {
        "passed": not any(critical_failures.values()),
        "checks": critical_failures,
        "unreachable_documentation_urls": invalid_doc_urls,
        "duplicate_skill_aliases": 0,
    }


def _persist_snapshot(snapshot: dict[str, Any]) -> None:
    connection = _connect()
    try:
        with connection:
            connection.execute(
                "INSERT INTO market_dataset_runs (snapshot_id, collected_at, payload_json) VALUES (?, ?, ?)",
                (
                    snapshot["snapshot_id"],
                    snapshot["collected_at"],
                    json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")),
                ),
            )
            for job in snapshot["jobs"]:
                connection.execute(
                    """
                    INSERT INTO market_dataset_jobs (
                        snapshot_id, job_id, career_track, source_url,
                        posting_date, raw_description
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot["snapshot_id"],
                        job["job_id"],
                        job["career_track"],
                        job["source_url"],
                        job["posting_date"],
                        job["raw_description"],
                    ),
                )
                for evidence in job["skills"]:
                    connection.execute(
                        """
                        INSERT INTO market_dataset_skill_evidence (
                            snapshot_id, job_id, career_track, skill_id,
                            requirement_type, original_mention, evidence
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            snapshot["snapshot_id"],
                            job["job_id"],
                            job["career_track"],
                            evidence["skill_id"],
                            evidence["requirement_type"],
                            evidence["original_mention"],
                            evidence["evidence"],
                        ),
                    )
    except sqlite3.Error as exc:
        connection.rollback()
        raise MarketDatasetError(
            "Could not persist the market dataset in the local SQLite database."
        ) from exc
    finally:
        connection.close()


def _write_exports(snapshot: dict[str, Any]) -> dict[str, str]:
    directory = _export_dir()
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "pakistan_market_skills.json"
    jobs_path = directory / "pakistan_market_jobs.csv"
    demand_path = directory / "pakistan_market_skill_demand.csv"
    evidence_path = directory / "pakistan_market_skill_evidence.csv"

    export_paths = {
        "json": str(json_path),
        "jobs_csv": str(jobs_path),
        "skill_demand_csv": str(demand_path),
        "skill_evidence_csv": str(evidence_path),
    }
    snapshot["exports"] = export_paths
    json_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    with jobs_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = (
            "job_id", "job_title", "company", "location", "career_track",
            "posting_date", "date_status", "source", "source_url",
            "collected_at", "raw_description",
        )
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for job in snapshot["jobs"]:
            writer.writerow({field: job.get(field) for field in fields})
    with demand_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = (
            "career_track", "skill_id", "name", "category", "mandatory_jobs",
            "preferred_jobs", "alternative_jobs", "total_jobs", "denominator_jobs",
            "demand_percent", "most_recent_date", "verification_status", "documentation_title",
            "documentation_url", "verification_source_type",
            "verification_explanation", "jobs_by_city",
        )
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for skills in snapshot["skills_by_track"].values():
            for skill in skills:
                row = {field: skill.get(field) for field in fields}
                row["skill_id"] = skill["id"]
                row["verification_status"] = skill["verification"]["verification_status"]
                row["documentation_title"] = skill["verification"]["documentation_title"]
                row["documentation_url"] = skill["verification"]["documentation_url"]
                row["verification_source_type"] = skill["verification"]["verification_source_type"]
                row["verification_explanation"] = skill["verification"]["verification_explanation"]
                row["jobs_by_city"] = json.dumps(skill["jobs_by_city"], ensure_ascii=False)
                writer.writerow(row)
    with evidence_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = (
            "job_id", "career_track", "job_title", "company", "source_url",
            "skill_id", "skill_name", "category", "requirement_type",
            "original_mention", "evidence", "verification_status",
            "documentation_title", "documentation_url",
        )
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        demand_by_track = {
            track: {skill["id"]: skill for skill in skills}
            for track, skills in snapshot["skills_by_track"].items()
        }
        for job in snapshot["jobs"]:
            for evidence in job["skills"]:
                verification = demand_by_track[job["career_track"]].get(
                    evidence["skill_id"], {}
                ).get("verification", {})
                writer.writerow(
                    {
                        "job_id": job["job_id"],
                        "career_track": job["career_track"],
                        "job_title": job["job_title"],
                        "company": job["company"],
                        "source_url": job["source_url"],
                        "skill_id": evidence["skill_id"],
                        "skill_name": evidence["skill_name"],
                        "category": evidence["category"],
                        "requirement_type": evidence["requirement_type"],
                        "original_mention": evidence["original_mention"],
                        "evidence": evidence["evidence"],
                        "verification_status": verification.get("verification_status"),
                        "documentation_title": verification.get("documentation_title"),
                        "documentation_url": verification.get("documentation_url"),
                    }
                )

    return export_paths


def collect_market_dataset(window_days: int = DEFAULT_WINDOW_DAYS) -> dict[str, Any]:
    """Collect, verify, persist, and export a bounded two-track dataset."""
    if window_days <= 0:
        raise ValueError("window_days must be a positive integer.")
    validate_taxonomy()
    collected_at = datetime.now(UTC)
    cutoff = collected_at - timedelta(days=window_days)
    candidates_by_track: dict[CareerTrack, list[dict[str, Any]]] = {}
    exclusions: list[dict[str, Any]] = []
    source_status: list[dict[str, Any]] = []
    for track in CareerTrack:
        candidates, excluded, statuses = _collect_track(track, collected_at)
        candidates_by_track[track] = candidates
        exclusions.extend(excluded)
        source_status.extend(statuses)

    eligible_jobs: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for track, candidates in candidates_by_track.items():
        seen_fingerprints: set[tuple[str, str, str]] = set()
        for candidate in candidates:
            reason = None
            if not candidate["job_title"]:
                reason = "missing_job_title"
            elif not _source_allowed(candidate["source_url"], candidate["source"]):
                reason = "missing_or_disallowed_source_url"
            elif not candidate["raw_description"].strip():
                reason = "empty_job_description"
            elif _canonical_url(candidate["source_url"]) in seen_urls:
                reason = "duplicate_source_url"
            elif not _is_relevant(
                track,
                candidate["job_title"],
                candidate["raw_description"],
            ):
                reason = "job_description_out_of_scope"
            else:
                fingerprint = (
                    (candidate["company"] or "").casefold(),
                    candidate["job_title"].casefold(),
                    (candidate["location"] or "").casefold(),
                )
                if fingerprint[0] and fingerprint in seen_fingerprints:
                    reason = "duplicate_company_title_location"

            if reason:
                exclusions.append(
                    {
                        "career_track": track.value,
                        "source": candidate["source"],
                        "job_title": candidate["job_title"],
                        "source_url": candidate["source_url"],
                        "reason": reason,
                    }
                )
                continue

            candidate["job_id"] = _fingerprint(candidate)
            parsed_date = _parse_date(candidate["posting_date"])
            if parsed_date and parsed_date > collected_at:
                exclusions.append(
                    {
                        "career_track": track.value,
                        "source": candidate["source"],
                        "job_title": candidate["job_title"],
                        "source_url": candidate["source_url"],
                        "reason": "posting_date_in_future_or_invalid",
                    }
                )
                continue
            if parsed_date and parsed_date < cutoff:
                exclusions.append(
                    {
                        "career_track": track.value,
                        "source": candidate["source"],
                        "job_title": candidate["job_title"],
                        "source_url": candidate["source_url"],
                        "reason": "outside_90_day_window",
                    }
                )
                continue
            candidate["date_status"] = "within_window" if parsed_date else "undated"
            candidate["posting_date"] = parsed_date.date().isoformat() if parsed_date else None
            seen_urls.add(_canonical_url(candidate["source_url"]))
            if candidate["company"]:
                seen_fingerprints.add(
                    (
                        candidate["company"].casefold(),
                        candidate["job_title"].casefold(),
                        (candidate["location"] or "").casefold(),
                    )
                )
            eligible_jobs.append(candidate)

    eligible_jobs.sort(
        key=lambda job: (
            job["posting_date"] is None,
            job["posting_date"] or "",
            job["career_track"],
        ),
        reverse=True,
    )
    if len(eligible_jobs) > MAX_TOTAL_JOBS:
        for job in eligible_jobs[MAX_TOTAL_JOBS:]:
            exclusions.append(
                {
                    "career_track": job["career_track"],
                    "source": job["source"],
                    "job_title": job["job_title"],
                    "source_url": job["source_url"],
                    "reason": "collection_cap_300",
                }
            )
        eligible_jobs = eligible_jobs[:MAX_TOTAL_JOBS]

    observed: dict[CareerTrack, dict[str, dict[str, str]]] = {}
    for job in eligible_jobs:
        track = CareerTrack(job["career_track"])
        track_observed = observed.setdefault(track, {})
        for evidence in job["skills"]:
            track_observed[evidence["skill_id"]] = {
                "id": evidence["skill_id"],
                "name": evidence["skill_name"],
                "category": evidence["category"],
            }

    verification_by_track: dict[CareerTrack, dict[str, dict[str, Any]]] = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {
            pool.submit(verify_skill, skill, track): (track, skill_id)
            for track, skills in observed.items()
            for skill_id, skill in skills.items()
        }
        for future, (track, skill_id) in futures.items():
            verification_by_track.setdefault(track, {})[skill_id] = future.result()

    skills_by_track = {
        track.value: _demand_for_track(
            track,
            [job for job in eligible_jobs if job["career_track"] == track.value],
            verification_by_track.get(track, {}),
        )
        for track in CareerTrack
    }
    quality_checks = _quality_checks(eligible_jobs, skills_by_track)
    if not quality_checks["passed"]:
        raise MarketDatasetError(
            "Dataset quality checks failed: "
            + json.dumps(quality_checks["checks"], sort_keys=True)
        )
    dated_jobs_by_track = {
        track.value: sum(
            job["date_status"] == "within_window"
            for job in eligible_jobs
            if job["career_track"] == track.value
        )
        for track in CareerTrack
    }
    undated_by_track = {
        track.value: sum(
            job["date_status"] == "undated"
            for job in eligible_jobs
            if job["career_track"] == track.value
        )
        for track in CareerTrack
    }
    report = {
        "total_jobs_discovered": sum(
            int(source.get("discovered_count", 0)) for source in source_status
        ),
        "discovery_count_note": (
            "Sum of provider-returned records before cross-source deduplication; "
            "it can include search excerpts that are excluded from the job dataset."
        ),
        "relevant_unique_jobs_collected": len(eligible_jobs),
        "dated_jobs_in_window": sum(dated_jobs_by_track.values()),
        "undated_jobs_separate": sum(undated_by_track.values()),
        "jobs_by_track": {
            track.value: {
                "dated_within_window": dated_jobs_by_track[track.value],
                "undated": undated_by_track[track.value],
            }
            for track in CareerTrack
        },
        "jobs_excluded": len(exclusions),
        "exclusions_by_reason": {
            reason: sum(item["reason"] == reason for item in exclusions)
            for reason in sorted({item["reason"] for item in exclusions})
        },
        "date_range": {
            "from": cutoff.date().isoformat(),
            "through": collected_at.date().isoformat(),
            "window_days": window_days,
        },
        "source_status": source_status,
        "verification_api": (
            next(
                (
                    skill["search_status"]
                    for skills in verification_by_track.values()
                    for skill in skills.values()
                    if "not configured" in skill["search_status"]
                ),
                "LangSearch documentation search completed for observed skills.",
            )
            if verification_by_track
            else "No skills with posting evidence required documentation search."
        ),
        "verification_status_counts": {
            track.value: {
                status: sum(
                    skill["verification"]["verification_status"] == status
                    for skill in skills_by_track[track.value]
                )
                for status in (
                    "verified",
                    "partially_verified",
                    "unverified",
                    "needs_manual_review",
                )
            }
            for track in CareerTrack
        },
        "limitations": [
            "The collected sample is not a census of Pakistan's job market.",
            "Search snippets are not counted as full job postings or as skill evidence.",
            "Undated postings are exported separately and excluded from the 90-day demand denominator.",
            "Skill demand is counted once per unique posting; one posting may count in both mandatory and preferred totals when it uses both labels.",
            "Explicit one-of technology options are retained as alternatives rather than mislabeled as individually mandatory or preferred.",
            "Only evidence within explicit requirement/qualification sections or sentences is extracted; responsibilities and incidental mentions are excluded.",
            "Unverified skills remain in the export and are excluded from verified-only analytics.",
            "Mustakbil robots.txt permitted this crawler, but its terms of service could not be verified; do not scale collection from this source until reviewed.",
        ],
    }
    snapshot = {
        "snapshot_id": str(uuid4()),
        "collected_at": collected_at.isoformat(),
        "report": report,
        "jobs": eligible_jobs,
        "skills_by_track": skills_by_track,
        "verified_skill_demand_by_track": {
            track: [
                skill
                for skill in skills
                if skill["verification"]["verification_status"] == "verified"
            ]
            for track, skills in skills_by_track.items()
        },
        "quality_checks": quality_checks,
        "excluded_candidates": exclusions,
        "exports": {},
    }
    snapshot["exports"] = _write_exports(snapshot)
    _persist_snapshot(snapshot)
    return snapshot


def get_latest_market_dataset() -> dict[str, Any] | None:
    try:
        connection = _connect()
        try:
            row = connection.execute(
                "SELECT payload_json FROM market_dataset_runs "
                "ORDER BY collected_at DESC LIMIT 1"
            ).fetchone()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise MarketDatasetError("Could not read the persisted market dataset.") from exc
    if row is None:
        return None
    try:
        return json.loads(row[0])
    except (json.JSONDecodeError, TypeError) as exc:
        raise MarketDatasetError("The persisted market dataset is invalid JSON.") from exc


def get_market_dataset_export_path(export_name: str) -> Path:
    exports = {
        "json": "pakistan_market_skills.json",
        "jobs": "pakistan_market_jobs.csv",
        "skill-demand": "pakistan_market_skill_demand.csv",
        "skill-evidence": "pakistan_market_skill_evidence.csv",
    }
    if export_name not in exports:
        raise ValueError("Unknown dataset export.")
    path = _export_dir() / exports[export_name]
    if not path.is_file():
        raise FileNotFoundError("No market dataset export exists yet; refresh first.")
    return path
