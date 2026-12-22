"""Convert explicitly authorized local media into timestamped Whisper chunks."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


MAX_SOURCE_BYTES = 1_000_000_000
MAX_TRANSCRIPTION_CHUNK_BYTES = 24 * 1024 * 1024
DEFAULT_CHUNK_SECONDS = 300


class AudioExtractionError(RuntimeError):
    """Authorized local media could not be converted into audio chunks."""


@dataclass(frozen=True)
class AudioChunk:
    path: Path
    start_seconds: float


def _ffmpeg_executable() -> str:
    configured = os.getenv("FFMPEG_PATH", "").strip()
    if configured:
        executable = Path(configured).expanduser()
        if executable.is_file():
            return str(executable)
        raise AudioExtractionError("FFMPEG_PATH does not point to an executable file.")

    executable = shutil.which("ffmpeg")
    if executable:
        return executable

    try:
        from imageio_ffmpeg import get_ffmpeg_exe

        return get_ffmpeg_exe()
    except ImportError as exc:
        raise AudioExtractionError(
            "FFmpeg is required. Install imageio-ffmpeg or configure FFMPEG_PATH."
        ) from exc


def extract_audio_chunks(
    source_path: str | Path,
    output_dir: str | Path,
    *,
    authorized: bool,
    chunk_seconds: int | None = None,
) -> list[AudioChunk]:
    """Extract mono 16 kHz FLAC chunks; remote URLs are deliberately rejected."""
    if not authorized:
        raise AudioExtractionError(
            "Audio extraction requires confirmation that you are authorized "
            "to process this media."
        )

    source = Path(source_path).expanduser()
    if "://" in str(source_path):
        raise AudioExtractionError("Remote media URLs cannot be downloaded or extracted.")
    try:
        source = source.resolve(strict=True)
    except OSError as exc:
        raise AudioExtractionError("The authorized media file could not be found.") from exc
    if not source.is_file():
        raise AudioExtractionError("The authorized media source must be a regular file.")
    if source.stat().st_size > MAX_SOURCE_BYTES:
        raise AudioExtractionError("The media file exceeds the 1 GB processing limit.")

    selected_chunk_seconds = chunk_seconds or int(
        os.getenv("TRANSCRIPTION_CHUNK_SECONDS", str(DEFAULT_CHUNK_SECONDS))
    )
    if not 60 <= selected_chunk_seconds <= 600:
        raise AudioExtractionError(
            "TRANSCRIPTION_CHUNK_SECONDS must be between 60 and 600."
        )

    destination = Path(output_dir).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    pattern = destination / "audio-%04d.flac"
    command = [
        _ffmpeg_executable(),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:a:0",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "flac",
        "-f",
        "segment",
        "-segment_time",
        str(selected_chunk_seconds),
        "-reset_timestamps",
        "1",
        str(pattern),
    ]
    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=60 * 60,
        )
    except subprocess.TimeoutExpired as exc:
        raise AudioExtractionError("FFmpeg timed out while extracting audio.") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip().splitlines()
        message = detail[-1][:300] if detail else "FFmpeg could not decode the media."
        raise AudioExtractionError(message) from exc
    except OSError as exc:
        raise AudioExtractionError("FFmpeg could not be started.") from exc

    files = sorted(destination.glob("audio-*.flac"))
    if not files:
        raise AudioExtractionError("The authorized media contains no extractable audio.")
    chunks = [AudioChunk(path=path, start_seconds=index * selected_chunk_seconds) for index, path in enumerate(files)]
    if any(chunk.path.stat().st_size > MAX_TRANSCRIPTION_CHUNK_BYTES for chunk in chunks):
        raise AudioExtractionError(
            "An audio chunk exceeds the Whisper provider size limit; "
            "reduce TRANSCRIPTION_CHUNK_SECONDS."
        )
    return chunks
