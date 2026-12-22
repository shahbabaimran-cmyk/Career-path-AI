"""Short diagnostic quiz and in-process assessment result store."""

from __future__ import annotations

from collections import OrderedDict
from contextlib import closing
from datetime import UTC, datetime
import sqlite3
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from agents.quiz_fresh import freshen, recall
from app.agent_schemas import (
    AssessedSkill,
    AssessmentQuestion,
    AssessmentQuestions,
    AssessmentReport,
    AssessmentSubmission,
    CareerTrack,
    MarketProfile,
)
from app.roadmap.prerequisites import expand_prerequisites
from app.roadmap.schemas import SkillLevel


_QUESTION_BANK: dict[CareerTrack, tuple[dict, ...]] = {
    CareerTrack.WEB_DEVELOPMENT: (
        {
            "id": "html-css",
            "name": "HTML/CSS",
            "items": (
                ("Which HTML element is best for a page's main navigation?", {"A": "<nav>", "B": "<span>", "C": "<b>", "D": "<br>"}, "A"),
                ("Which CSS feature is designed for two-dimensional page layouts?", {"A": "Float", "B": "CSS Grid", "C": "Text transform", "D": "z-index"}, "B"),
            ),
        },
        {
            "id": "javascript",
            "name": "JavaScript",
            "items": (
                ("Which declaration is block-scoped and cannot be reassigned?", {"A": "var", "B": "let", "C": "const", "D": "function"}, "C"),
                ("What does an async function return?", {"A": "A Promise", "B": "A DOM node", "C": "A CSS rule", "D": "Always a string"}, "A"),
            ),
        },
        {
            "id": "typescript",
            "name": "TypeScript",
            "items": (
                ("What does TypeScript add to JavaScript?", {"A": "Static type checking", "B": "A browser-only runtime", "C": "A relational database", "D": "CSS layout rules"}, "A"),
                ("How should a value of type `unknown` be used safely?", {"A": "Assume it has every property", "B": "Narrow or validate it before use", "C": "Convert it to HTML", "D": "Skip type checking"}, "B"),
            ),
        },
        {
            "id": "react",
            "name": "React",
            "items": (
                ("What should be used to store a component value that changes over time?", {"A": "Local storage only", "B": "React state", "C": "A CSS selector", "D": "An HTML comment"}, "B"),
                ("Why should mapped React elements have stable keys?", {"A": "To help React track item identity", "B": "To encrypt the list", "C": "To trigger CSS Grid", "D": "To prevent network requests"}, "A"),
            ),
        },
        {
            "id": "nodejs",
            "name": "Node.js",
            "items": (
                ("Which Node.js module provides a built-in HTTP server API?", {"A": "node:http", "B": "node:css", "C": "node:sql", "D": "node:jsx"}, "A"),
                ("What is a benefit of Node.js asynchronous I/O?", {"A": "It can handle I/O without blocking the event loop while waiting", "B": "It removes the need for error handling", "C": "It makes every operation run on a GPU", "D": "It guarantees database consistency"}, "A"),
            ),
        },
        {
            "id": "rest-apis",
            "name": "REST APIs",
            "items": (
                ("Which HTTP method is conventionally used to retrieve a resource?", {"A": "GET", "B": "PATCH", "C": "DELETE", "D": "CONNECT"}, "A"),
                ("What does an HTTP 404 response indicate?", {"A": "The resource was not found", "B": "The request succeeded", "C": "The server is encrypted", "D": "The client is authenticated"}, "A"),
            ),
        },
        {
            "id": "sql",
            "name": "SQL",
            "items": (
                ("What does a SQL JOIN do?", {"A": "Combines related rows from tables", "B": "Deletes a database", "C": "Formats a webpage", "D": "Starts a server"}, "A"),
                ("Which clause filters rows before grouping?", {"A": "ORDER BY", "B": "WHERE", "C": "LIMIT", "D": "CREATE"}, "B"),
            ),
        },
        {
            "id": "git",
            "name": "Git",
            "items": (
                ("What does `git commit` record?", {"A": "A snapshot of staged changes", "B": "A new remote repository", "C": "A package installation", "D": "A browser session"}, "A"),
                ("What is a Git branch primarily used for?", {"A": "Isolated lines of development", "B": "Compressing image files", "C": "Managing DNS", "D": "Running database queries"}, "A"),
            ),
        },
        {
            "id": "testing",
            "name": "Software Testing",
            "items": (
                ("What is the primary focus of a unit test?", {"A": "A small unit of behavior in isolation", "B": "The entire production network", "C": "A visual design system only", "D": "Database hosting costs"}, "A"),
                ("What does an assertion do in a test?", {"A": "Checks an expected result", "B": "Publishes a package", "C": "Creates a user account", "D": "Starts a container"}, "A"),
            ),
        },
        {
            "id": "docker",
            "name": "Docker",
            "items": (
                ("What does a Docker image represent?", {"A": "A packaged template used to create containers", "B": "A running SQL query", "C": "A source-control branch", "D": "A browser stylesheet"}, "A"),
                ("What is a Dockerfile commonly used for?", {"A": "Defining steps to build an image", "B": "Storing database rows", "C": "Writing HTTP responses", "D": "Managing Git commits"}, "A"),
            ),
        },
    ),
    CareerTrack.ML_AI_ENGINEERING: (
        {
            "id": "python",
            "name": "Python",
            "items": (
                ("Which Python collection maps unique keys to values?", {"A": "list", "B": "dict", "C": "tuple", "D": "set"}, "B"),
                ("What is the purpose of a context manager used with `with`?", {"A": "Manage setup and cleanup around a block", "B": "Compile a model", "C": "Sort a DataFrame", "D": "Create a virtual machine"}, "A"),
            ),
        },
        {
            "id": "numpy",
            "name": "NumPy",
            "items": (
                ("Which NumPy object is designed for efficient n-dimensional arrays?", {"A": "ndarray", "B": "Series", "C": "DataFrame", "D": "QuerySet"}, "A"),
                ("What does broadcasting allow NumPy to do?", {"A": "Operate on compatible array shapes without manually copying values", "B": "Send arrays over HTTP", "C": "Train a neural network", "D": "Render a chart"}, "A"),
            ),
        },
        {
            "id": "pandas",
            "name": "Pandas",
            "items": (
                ("Which Pandas structure is designed for labeled two-dimensional tabular data?", {"A": "DataFrame", "B": "ndarray only", "C": "TensorBoard", "D": "HTTPResponse"}, "A"),
                ("What does `groupby` commonly support?", {"A": "Grouping rows for aggregate analysis", "B": "Compiling Python", "C": "Serving a model", "D": "Creating a virtual environment"}, "A"),
            ),
        },
        {
            "id": "sql",
            "name": "SQL",
            "items": (
                ("What does a SQL JOIN do?", {"A": "Combines related rows from tables", "B": "Deletes a database", "C": "Formats a webpage", "D": "Starts a server"}, "A"),
                ("Which clause filters rows before grouping?", {"A": "ORDER BY", "B": "WHERE", "C": "LIMIT", "D": "CREATE"}, "B"),
            ),
        },
        {
            "id": "scikit-learn",
            "name": "scikit-learn",
            "items": (
                ("Which method commonly fits a scikit-learn estimator to training data?", {"A": "fit", "B": "render", "C": "compile_html", "D": "deploy_now"}, "A"),
                ("Why should evaluation data be kept separate from training data?", {"A": "To estimate performance on unseen examples", "B": "To increase the number of labels", "C": "To remove all features", "D": "To make training deterministic"}, "A"),
            ),
        },
        {
            "id": "pytorch",
            "name": "PyTorch",
            "items": (
                ("What does autograd provide in PyTorch?", {"A": "Automatic differentiation", "B": "HTML validation", "C": "SQL migrations", "D": "Image compression"}, "A"),
                ("What does `model.eval()` generally do?", {"A": "Switches modules to evaluation behavior", "B": "Deletes model weights", "C": "Starts a training epoch", "D": "Exports a notebook"}, "A"),
            ),
        },
        {
            "id": "tensorflow",
            "name": "TensorFlow",
            "items": (
                ("Which API is commonly used to define and train high-level TensorFlow models?", {"A": "tf.keras", "B": "node:http", "C": "React Router", "D": "SQLAlchemy"}, "A"),
                ("What does `model.fit()` do in Keras?", {"A": "Trains a model on input data", "B": "Deletes model weights", "C": "Renders a webpage", "D": "Creates a database table"}, "A"),
            ),
        },
        {
            "id": "rest-apis",
            "name": "REST APIs",
            "items": (
                ("Which HTTP method is conventionally used to retrieve a resource?", {"A": "GET", "B": "PATCH", "C": "DELETE", "D": "CONNECT"}, "A"),
                ("What does an HTTP 404 response indicate?", {"A": "The resource was not found", "B": "The request succeeded", "C": "The server is encrypted", "D": "The client is authenticated"}, "A"),
            ),
        },
        {
            "id": "docker",
            "name": "Docker",
            "items": (
                ("What does a Docker image represent?", {"A": "A packaged template used to create containers", "B": "A running SQL query", "C": "A source-control branch", "D": "A browser stylesheet"}, "A"),
                ("What is a Dockerfile commonly used for?", {"A": "Defining steps to build an image", "B": "Storing database rows", "C": "Writing HTTP responses", "D": "Managing Git commits"}, "A"),
            ),
        },
        {
            "id": "llm-rag",
            "name": "LLMs and RAG",
            "items": (
                ("What is a core purpose of retrieval-augmented generation?", {"A": "Provide retrieved context to a language model", "B": "Replace all tests with prompts", "C": "Compress model weights", "D": "Remove source citations"}, "A"),
                ("Why should retrieved passages be cited in a grounded answer?", {"A": "To make supporting sources traceable", "B": "To increase token randomness", "C": "To hide uncertainty", "D": "To guarantee correctness"}, "A"),
            ),
        },
    ),
}

_DEFAULT_ASSESSMENT_SKILL_IDS: dict[CareerTrack, frozenset[str]] = {
    CareerTrack.WEB_DEVELOPMENT: frozenset(
        {"html-css", "javascript", "react", "rest-apis", "git"}
    ),
    CareerTrack.ML_AI_ENGINEERING: frozenset(
        {"python", "numpy", "scikit-learn", "pytorch", "llm-rag"}
    ),
}

_LEVEL_BY_SCORE = {
    0: SkillLevel.BEGINNER,
    1: SkillLevel.INTERMEDIATE,
    2: SkillLevel.ADVANCED,
}
_REPORTS: OrderedDict[UUID, AssessmentReport] = OrderedDict()
_REPORT_LOCK = Lock()
_MAX_STORED_REPORTS = 500
_REPORT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "agent_state.sqlite3"


class AssessmentNotFoundError(LookupError):
    """The assessment result is not available in this process."""


class AssessmentPersistenceError(RuntimeError):
    """The assessment result could not be saved for later roadmap requests."""


def _persist_report(report: AssessmentReport) -> None:
    try:
        _REPORT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(_REPORT_DB_PATH, timeout=10)) as connection:
            with connection:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS assessment_reports "
                    "(assessment_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, report_json TEXT NOT NULL)"
                )
                connection.execute(
                    "INSERT OR REPLACE INTO assessment_reports "
                    "(assessment_id, created_at, report_json) VALUES (?, ?, ?)",
                    (
                        str(report.assessment_id),
                        report.assessed_at.isoformat(),
                        report.model_dump_json(),
                    ),
                )
                connection.execute(
                    "DELETE FROM assessment_reports WHERE assessment_id NOT IN "
                    "(SELECT assessment_id FROM assessment_reports "
                    "ORDER BY created_at DESC LIMIT ?)",
                    (_MAX_STORED_REPORTS,),
                )
    except sqlite3.Error as exc:
        raise AssessmentPersistenceError(
            "The assessment was scored but could not be saved. Check local database access and retry."
        ) from exc
    except OSError as exc:
        raise AssessmentPersistenceError(
            "The assessment was scored but could not be saved. Check local database access and retry."
        ) from exc


def _assessment_bank(
    track: CareerTrack,
    market_profile: MarketProfile | None,
) -> tuple[list[dict], list[str]]:
    if market_profile is None:
        selected_ids = _DEFAULT_ASSESSMENT_SKILL_IDS[track]
        return (
            [skill for skill in _QUESTION_BANK[track] if skill["id"] in selected_ids],
            [],
        )
    if market_profile.career_track != track:
        raise ValueError("The market profile career track does not match the assessment.")

    market_skill_ids = {
        skill.skill_id for skill in market_profile.skills if skill.required_mentions > 0
    }
    if not market_skill_ids:
        raise ValueError(
            "No explicit required job skills are available for this career track. "
            "Refresh market data before starting the assessment."
        )

    bank_skill_ids = {skill["id"] for skill in _QUESTION_BANK[track]}
    selected_ids = expand_prerequisites(track, market_skill_ids, bank_skill_ids)
    ordered_market_skill_ids = [
        skill["id"]
        for skill in _QUESTION_BANK[track]
        if skill["id"] in market_skill_ids
    ]
    return (
        [skill for skill in _QUESTION_BANK[track] if skill["id"] in selected_ids],
        ordered_market_skill_ids,
    )


def get_assessment_questions(
    track: CareerTrack,
    market_profile: MarketProfile | None = None,
) -> AssessmentQuestions:
    bank, market_skill_ids = _assessment_bank(track, market_profile)
    bank = freshen(bank)
    questions = [
        AssessmentQuestion(
            question_id=f"{skill['id']}-q{index}",
            skill_id=skill["id"],
            skill_name=skill["name"],
            prompt=prompt,
            options=options,
        )
        for skill in bank
        for index, (prompt, options, _) in enumerate(skill["items"], start=1)
    ]
    return AssessmentQuestions(
        career_track=track,
        questions=questions,
        market_snapshot_id=market_profile.snapshot_id if market_profile else None,
        market_skill_ids=market_skill_ids,
        limitations=[
            "This short quiz is a screening signal, not a certification or a substitute for project review.",
            "Two multiple-choice questions per skill provide limited evidence; use the result as an initial estimate.",
            (
                "Questions cover explicitly required skills from the current market snapshot and include their known prerequisites."
                if market_profile
                else "This assessment uses the default foundational skill set because no market profile was supplied."
            ),
        ],
    )


def submit_assessment(
    submission: AssessmentSubmission,
    market_profile: MarketProfile | None = None,
) -> AssessmentReport:
    if market_profile and submission.market_snapshot_id != market_profile.snapshot_id:
        raise ValueError(
            "Market requirements changed after this skills check was created. "
            "Reload the assessment and try again."
        )
    if not market_profile and submission.market_snapshot_id:
        raise ValueError(
            "A market snapshot is required to submit this market-based assessment."
        )
    bank, _ = _assessment_bank(submission.career_track, market_profile)
    bank = recall(bank)
    question_ids = {
        f"{skill['id']}-q{index}"
        for skill in bank
        for index in range(1, len(skill["items"]) + 1)
    }
    submitted_ids = set(submission.answers)
    if submitted_ids != question_ids:
        missing = sorted(question_ids - submitted_ids)
        unexpected = sorted(submitted_ids - question_ids)
        raise ValueError(
            f"Answer every assessment question exactly once (missing={missing}, "
            f"unexpected={unexpected})."
        )

    skills: list[AssessedSkill] = []
    for skill in bank:
        correct = 0
        for index, (_, options, correct_answer) in enumerate(skill["items"], start=1):
            question_id = f"{skill['id']}-q{index}"
            answer = submission.answers[question_id]
            if answer not in options:
                raise ValueError(f"Invalid option for question '{question_id}'.")
            correct += answer == correct_answer
        skills.append(
            AssessedSkill(
                skill_id=skill["id"],
                skill_name=skill["name"],
                correct_answers=correct,
                question_count=len(skill["items"]),
                assessed_level=_LEVEL_BY_SCORE[correct],
                confidence=0.45,
            )
        )

    report = AssessmentReport(
        assessment_id=uuid4(),
        career_track=submission.career_track,
        assessed_at=datetime.now(UTC),
        skills=skills,
        market_snapshot_id=market_profile.snapshot_id if market_profile else None,
        limitations=[
            "The score is based on two multiple-choice questions per skill and should be treated as a rough screening estimate.",
            "Confidence is intentionally conservative; practical project evidence can produce a more reliable competency estimate.",
            (
                "This result is tied to the market snapshot used to select the assessment skills."
                if market_profile
                else "This result uses the default foundational assessment and is not tied to a market snapshot."
            ),
        ],
    )
    _persist_report(report)
    with _REPORT_LOCK:
        _REPORTS[report.assessment_id] = report
        _REPORTS.move_to_end(report.assessment_id)
        while len(_REPORTS) > _MAX_STORED_REPORTS:
            _REPORTS.popitem(last=False)
    return report


def get_assessment_report(assessment_id: UUID) -> AssessmentReport:
    with _REPORT_LOCK:
        report = _REPORTS.get(assessment_id)
        if report is not None:
            _REPORTS.move_to_end(assessment_id)
            return report

    if not _REPORT_DB_PATH.exists():
        raise AssessmentNotFoundError("Assessment was not found or has expired.")
    try:
        with closing(sqlite3.connect(_REPORT_DB_PATH, timeout=10)) as connection:
            row = connection.execute(
                "SELECT report_json FROM assessment_reports WHERE assessment_id = ?",
                (str(assessment_id),),
            ).fetchone()
    except (sqlite3.Error, OSError) as exc:
        raise AssessmentPersistenceError("Could not read the saved assessment.") from exc
    if row is None:
        raise AssessmentNotFoundError("Assessment was not found or has expired.")
    try:
        report = AssessmentReport.model_validate_json(row[0])
    except ValueError as exc:
        raise AssessmentPersistenceError("The saved assessment record is invalid.") from exc
    with _REPORT_LOCK:
        _REPORTS[assessment_id] = report
        _REPORTS.move_to_end(assessment_id)
    return report
