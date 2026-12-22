"""Persistent, per-track storage for authorized video transcripts and modules."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator

from app.agent_schemas import CareerTrack, LearningModule, YouTubeVideo


_STORE_LOCK = threading.RLock()
_DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "youtube_transcripts.sqlite3"


def _database_path() -> Path:
    return Path(os.getenv("TRANSCRIPT_DB_PATH", str(_DEFAULT_DB_PATH))).expanduser()


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS video_transcripts (
            career_track TEXT NOT NULL,
            video_id TEXT NOT NULL,
            title TEXT NOT NULL,
            channel TEXT NOT NULL,
            video_url TEXT NOT NULL,
            published_text TEXT,
            description TEXT,
            status TEXT NOT NULL,
            source TEXT,
            language TEXT,
            transcript_text TEXT,
            segments_json TEXT,
            modules_json TEXT,
            transcription_provider TEXT,
            transcription_model TEXT,
            media_sha256 TEXT,
            error TEXT,
            extraction_error TEXT,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (career_track, video_id)
        )
        """
    )
    connection.commit()
    return connection


@contextmanager
def _connection() -> Generator[sqlite3.Connection, None, None]:
    connection = _connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _video_values(video: YouTubeVideo) -> tuple[str, str, str, str | None, str | None]:
    return (
        video.title,
        video.channel,
        video.url,
        video.published_text,
        video.description,
    )


def get_transcript(track: CareerTrack, video_id: str) -> dict[str, Any] | None:
    with _STORE_LOCK, _connection() as connection:
        row = connection.execute(
            "SELECT * FROM video_transcripts WHERE career_track = ? AND video_id = ?",
            (track.value, video_id),
        ).fetchone()
    if row is None:
        return None

    record = dict(row)
    record["segments"] = json.loads(record["segments_json"] or "[]")
    record["modules"] = json.loads(record["modules_json"] or "[]")
    return record


def get_any_transcript(video_id: str) -> dict[str, Any] | None:
    with _STORE_LOCK, _connection() as connection:
        row = connection.execute(
            """
            SELECT * FROM video_transcripts
            WHERE video_id = ? AND transcript_text IS NOT NULL
            ORDER BY updated_at DESC
            LIMIT 1
            """,
            (video_id,),
        ).fetchone()
    if row is None:
        return None

    record = dict(row)
    record["segments"] = json.loads(record["segments_json"] or "[]")
    record["modules"] = json.loads(record["modules_json"] or "[]")
    return record


def save_status(
    track: CareerTrack,
    video: YouTubeVideo,
    *,
    status: str,
    error: str | None = None,
    source: str | None = None,
) -> None:
    title, channel, video_url, published_text, description = _video_values(video)
    with _STORE_LOCK, _connection() as connection:
        connection.execute(
            """
            INSERT INTO video_transcripts (
                career_track, video_id, title, channel, video_url, published_text,
                description, status, source, error, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(career_track, video_id) DO UPDATE SET
                title = excluded.title,
                channel = excluded.channel,
                video_url = excluded.video_url,
                published_text = excluded.published_text,
                description = excluded.description,
                status = CASE
                    WHEN video_transcripts.transcript_text IS NULL
                    THEN excluded.status ELSE video_transcripts.status END,
                source = COALESCE(excluded.source, video_transcripts.source),
                error = CASE
                    WHEN video_transcripts.transcript_text IS NULL
                    THEN excluded.error ELSE video_transcripts.error END,
                updated_at = datetime('now')
            """,
            (
                track.value,
                video.video_id,
                title,
                channel,
                video_url,
                published_text,
                description,
                status,
                source,
                (error or "")[:1000] or None,
            ),
        )


def save_transcript(
    track: CareerTrack,
    video: YouTubeVideo,
    *,
    source: str,
    language: str | None,
    transcript_text: str,
    segments: list[dict[str, Any]],
    provider: str | None = None,
    model: str | None = None,
    media_sha256: str | None = None,
) -> None:
    title, channel, video_url, published_text, description = _video_values(video)
    with _STORE_LOCK, _connection() as connection:
        connection.execute(
            """
            INSERT INTO video_transcripts (
                career_track, video_id, title, channel, video_url, published_text,
                description, status, source, language, transcript_text,
                segments_json, modules_json, transcription_provider,
                transcription_model, media_sha256, error, extraction_error,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'available', ?, ?, ?, ?, NULL,
                      ?, ?, ?, NULL, NULL, datetime('now'))
            ON CONFLICT(career_track, video_id) DO UPDATE SET
                title = excluded.title,
                channel = excluded.channel,
                video_url = excluded.video_url,
                published_text = excluded.published_text,
                description = excluded.description,
                status = 'available',
                source = excluded.source,
                language = excluded.language,
                transcript_text = excluded.transcript_text,
                segments_json = excluded.segments_json,
                modules_json = NULL,
                transcription_provider = excluded.transcription_provider,
                transcription_model = excluded.transcription_model,
                media_sha256 = excluded.media_sha256,
                error = NULL,
                extraction_error = NULL,
                updated_at = datetime('now')
            """,
            (
                track.value,
                video.video_id,
                title,
                channel,
                video_url,
                published_text,
                description,
                source,
                language,
                transcript_text[:500_000],
                json.dumps(segments, ensure_ascii=False),
                provider,
                model,
                media_sha256,
            ),
        )


def save_learning_modules(
    track: CareerTrack,
    video_id: str,
    modules: list[LearningModule],
) -> None:
    payload = json.dumps(
        [module.model_dump(mode="json") for module in modules],
        ensure_ascii=False,
    )
    with _STORE_LOCK, _connection() as connection:
        connection.execute(
            """
            UPDATE video_transcripts
            SET modules_json = ?, extraction_error = NULL, updated_at = datetime('now')
            WHERE career_track = ? AND video_id = ? AND transcript_text IS NOT NULL
            """,
            (payload, track.value, video_id),
        )


def save_extraction_error(
    track: CareerTrack,
    video_id: str,
    error: str,
) -> None:
    with _STORE_LOCK, _connection() as connection:
        connection.execute(
            """
            UPDATE video_transcripts
            SET extraction_error = ?, updated_at = datetime('now')
            WHERE career_track = ? AND video_id = ? AND transcript_text IS NOT NULL
            """,
            (error[:1000], track.value, video_id),
        )


def list_video_statuses(track: CareerTrack) -> list[dict[str, Any]]:
    with _STORE_LOCK, _connection() as connection:
        rows = connection.execute(
            """
            SELECT video_id, title, channel, video_url, published_text, description,
                   status, source, language, error, extraction_error, updated_at
            FROM video_transcripts
            WHERE career_track = ?
            ORDER BY updated_at DESC
            """,
            (track.value,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_learning_modules(track: CareerTrack) -> list[LearningModule]:
    with _STORE_LOCK, _connect() as connection:
        rows = connection.execute(
            """
            SELECT modules_json
            FROM video_transcripts
            WHERE career_track = ? AND modules_json IS NOT NULL
            ORDER BY updated_at DESC
            """,
            (track.value,),
        ).fetchall()
    return [
        LearningModule.model_validate(module)
        for row in rows
        for module in json.loads(row["modules_json"])
    ]
