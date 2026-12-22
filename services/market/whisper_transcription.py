"""Configurable Whisper transcription for FFmpeg-produced audio chunks."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from services.market.audio_extraction import AudioChunk


class TranscriptionError(RuntimeError):
    """A configured Whisper provider could not transcribe the audio."""


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    language: str | None
    segments: list[dict[str, float | str]]
    provider: str
    model: str


def _object_dict(value: object) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        result = value.model_dump()
        return result if isinstance(result, dict) else {}
    if isinstance(value, dict):
        return value
    return vars(value)


def _groq_chunks(
    chunks: list[AudioChunk],
    language: str | None,
) -> TranscriptionResult:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise TranscriptionError(
            "GROQ_API_KEY is required when TRANSCRIPTION_PROVIDER=groq."
        )

    from groq import APIError, Groq

    try:
        model = os.getenv("WHISPER_MODEL", "whisper-large-v3-turbo").strip()
        client = Groq(api_key=api_key, timeout=120, max_retries=3)
        texts: list[str] = []
        segments: list[dict[str, float | str]] = []
        detected_language: str | None = language
        for chunk in chunks:
            with chunk.path.open("rb") as audio_file:
                options: dict[str, Any] = {
                    "file": (chunk.path.name, audio_file, "audio/flac"),
                    "model": model,
                    "response_format": "verbose_json",
                    "timestamp_granularities": ["segment"],
                    "temperature": 0,
                }
                if language:
                    options["language"] = language
                response = client.audio.transcriptions.create(**options)
            payload = _object_dict(response)
            chunk_text = str(payload.get("text") or "").strip()
            if chunk_text:
                texts.append(chunk_text)
            detected_language = str(payload.get("language") or detected_language or "") or None
            for segment in payload.get("segments", []) or []:
                if not isinstance(segment, dict):
                    segment = _object_dict(segment)
                text = str(segment.get("text") or "").strip()
                if not text:
                    continue
                start = max(0.0, float(segment.get("start", 0)) + chunk.start_seconds)
                end = max(start, float(segment.get("end", start)) + chunk.start_seconds)
                segments.append(
                    {
                        "start_seconds": start,
                        "end_seconds": end,
                        "text": text,
                    }
                )
            if chunk_text and not payload.get("segments"):
                segments.append(
                    {
                        "start_seconds": chunk.start_seconds,
                        "end_seconds": chunk.start_seconds,
                        "text": chunk_text,
                    }
                )
    except TranscriptionError:
        raise
    except (OSError, ValueError, TypeError) as exc:
        raise TranscriptionError(
            f"Groq Whisper returned an invalid transcription ({type(exc).__name__})."
        ) from exc
    except APIError as exc:
        raise TranscriptionError(
            f"Groq Whisper request failed ({type(exc).__name__})."
        ) from exc

    transcript_text = "\n".join(texts).strip()
    if not transcript_text:
        raise TranscriptionError("Groq Whisper returned an empty transcript.")
    return TranscriptionResult(
        text=transcript_text,
        language=detected_language,
        segments=segments,
        provider="groq",
        model=model,
    )


def _local_whisper_chunks(
    chunks: list[AudioChunk],
    language: str | None,
) -> TranscriptionResult:
    try:
        whisper = importlib.import_module("whisper")
    except ModuleNotFoundError as exc:
        if exc.name == "whisper":
            raise TranscriptionError(
                "The local Whisper provider is not installed. Install openai-whisper "
                "or set TRANSCRIPTION_PROVIDER=groq."
            ) from exc
        raise

    model_name = os.getenv("LOCAL_WHISPER_MODEL", "base").strip()
    try:
        model = whisper.load_model(model_name)
        texts: list[str] = []
        segments: list[dict[str, float | str]] = []
        detected_language = language
        for chunk in chunks:
            result = model.transcribe(
                str(chunk.path),
                language=language,
                fp16=False,
                verbose=False,
            )
            chunk_text = str(result.get("text") or "").strip()
            if chunk_text:
                texts.append(chunk_text)
            detected_language = result.get("language") or detected_language
            for segment in result.get("segments", []):
                text = str(segment.get("text") or "").strip()
                if text:
                    start = max(
                        0.0,
                        float(segment.get("start", 0)) + chunk.start_seconds,
                    )
                    end = max(
                        start,
                        float(segment.get("end", start)) + chunk.start_seconds,
                    )
                    segments.append(
                        {
                            "start_seconds": start,
                            "end_seconds": end,
                            "text": text,
                        }
                    )
    except (OSError, ValueError, TypeError) as exc:
        raise TranscriptionError(
            f"Local Whisper failed ({type(exc).__name__})."
        ) from exc

    transcript_text = "\n".join(texts).strip()
    if not transcript_text:
        raise TranscriptionError("Local Whisper returned an empty transcript.")
    return TranscriptionResult(
        text=transcript_text,
        language=detected_language,
        segments=segments,
        provider="local-whisper",
        model=model_name,
    )


def transcribe_audio_chunks(
    chunks: list[AudioChunk],
    *,
    language: str | None = None,
) -> TranscriptionResult:
    if not chunks:
        raise TranscriptionError("No audio chunks were provided for transcription.")

    provider = os.getenv("TRANSCRIPTION_PROVIDER", "groq").strip().casefold()
    if provider == "groq":
        return _groq_chunks(chunks, language)
    if provider == "local-whisper":
        return _local_whisper_chunks(chunks, language)
    raise TranscriptionError(
        "TRANSCRIPTION_PROVIDER must be 'groq' or 'local-whisper'."
    )


def media_sha256(path: str | Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with Path(path).open("rb") as media_file:
        for chunk in iter(lambda: media_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
