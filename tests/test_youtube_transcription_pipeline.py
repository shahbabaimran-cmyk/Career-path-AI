import json
import struct
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent_schemas import (
    CareerTrack,
    LearningModule,
    TranscriptCitation,
    TranscriptClaim,
    TranscriptSkillMatch,
    YouTubeVideo,
)
from services.market import transcript_store, whisper_transcription
from services.market.audio_extraction import (
    AudioExtractionError,
    extract_audio_chunks,
)
from services.market.transcript_extraction import extract_learning_module
from services.market.transcript_extraction import _validated_skill_matches
from services.market.whisper_transcription import (
    TranscriptionError,
    transcribe_audio_chunks,
)
from services.market import youtube_transcripts
from services.market.youtube_captions import (
    CaptionSourceError,
    fetch_authorized_captions,
    parse_webvtt,
)
from services.market.youtube_oauth import YouTubeAuthorizationRequiredError


def _video() -> YouTubeVideo:
    return YouTubeVideo(
        video_id="abcdefghijk",
        title="Practical lesson",
        channel="Example",
        url="https://www.youtube.com/watch?v=abcdefghijk",
    )


def test_webvtt_parser_preserves_timestamps_and_cleans_caption_markup() -> None:
    document = parse_webvtt(
        "WEBVTT\n\n"
        "00:00:01.200 --> 00:00:02.500\n"
        "<v Teacher>React components</v> &amp; state\n\n"
        "00:00:02.500 --> 00:00:03.750\n"
        "React components &amp; state\n"
    )

    assert document.segments == [
        {
            "start_seconds": 1.2,
            "end_seconds": 3.75,
            "text": "React components & state",
        }
    ]


def test_caption_fetch_requires_oauth_and_uses_official_api(monkeypatch) -> None:
    def no_authorization():
        raise YouTubeAuthorizationRequiredError(
            "Authorize YouTube captions at /auth/youtube/authorize first."
        )

    monkeypatch.setattr(
        "services.market.youtube_captions.get_youtube_access_token",
        no_authorization,
    )
    with pytest.raises(CaptionSourceError, match="Authorize YouTube captions"):
        fetch_authorized_captions("abcdefghijk")

    requests = []

    class Response:
        status = 200

        def __init__(self, value: bytes) -> None:
            self.value = value

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _limit):
            return self.value

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        if "/captions?" in request.full_url:
            return Response(
                json.dumps(
                    {
                        "items": [
                            {
                                "id": "caption-id",
                                "snippet": {"language": "en", "trackKind": "ASR"},
                            }
                        ]
                    }
                ).encode()
            )
        return Response(
            b"WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nAuthorized words\n"
        )

    monkeypatch.setattr(
        "services.market.youtube_captions.get_youtube_access_token",
        lambda: "test-oauth-token",
    )
    monkeypatch.setattr("services.market.youtube_captions.urlopen", fake_urlopen)
    document = fetch_authorized_captions("abcdefghijk")

    assert document.language == "en"
    assert document.segments[0]["text"] == "Authorized words"
    assert len(requests) == 2
    assert all(
        request.get_header("Authorization") == "Bearer test-oauth-token"
        for request, _ in requests
    )
    assert all(timeout == 15 for _, timeout in requests)


def test_transcript_store_reuses_existing_transcript_and_status(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TRANSCRIPT_DB_PATH", str(tmp_path / "transcripts.sqlite3"))
    video = _video()
    transcript_store.save_transcript(
        CareerTrack.WEB_DEVELOPMENT,
        video,
        source="youtube_data_api",
        language="en",
        transcript_text="Exact spoken words",
        segments=[
            {"start_seconds": 0.0, "end_seconds": 2.0, "text": "Exact spoken words"}
        ],
    )
    transcript_store.save_status(
        CareerTrack.WEB_DEVELOPMENT,
        video,
        status="unavailable",
        error="later caption request failed",
    )

    record = transcript_store.get_transcript(
        CareerTrack.WEB_DEVELOPMENT,
        video.video_id,
    )
    assert record["status"] == "available"
    assert record["transcript_text"] == "Exact spoken words"
    assert len(transcript_store.list_video_statuses(CareerTrack.WEB_DEVELOPMENT)) == 1
    assert transcript_store.get_any_transcript(video.video_id)["transcript_text"] == (
        "Exact spoken words"
    )


def test_pipeline_reuses_valid_transcript_without_caption_or_whisper_calls(
    monkeypatch,
) -> None:
    video = _video()
    citation = TranscriptCitation(
        start_seconds=1,
        end_seconds=3,
        quote="React state and components",
    )
    module = LearningModule(
        module_id="46d82b4e-71e2-4c28-9ce9-965e353127dc",
        career_track=CareerTrack.WEB_DEVELOPMENT,
        video_id=video.video_id,
        video_title=video.title,
        video_url=video.url,
        skills_taught=[TranscriptSkillMatch(skill_id="react", evidence=[citation])],
        main_topics=[
            TranscriptClaim(text="React components", evidence=[citation])
        ],
    )
    record = {
        "transcript_text": "React state and components",
        "segments": [
            {
                "start_seconds": 1.0,
                "end_seconds": 3.0,
                "text": "React state and components",
            }
        ],
        "modules": [module.model_dump(mode="json")],
        "language": "en",
        "source": "youtube_data_api",
        "error": None,
        "extraction_error": None,
    }
    monkeypatch.setattr(youtube_transcripts, "get_transcript", lambda *_: record)
    monkeypatch.setattr(
        youtube_transcripts,
        "get_any_transcript",
        lambda *_: (_ for _ in ()).throw(AssertionError("valid cache must be reused")),
    )
    monkeypatch.setattr(
        youtube_transcripts,
        "fetch_authorized_captions",
        lambda *_: (_ for _ in ()).throw(AssertionError("captions must not be fetched")),
    )
    monkeypatch.setattr(
        youtube_transcripts,
        "extract_learning_module",
        lambda *_: (_ for _ in ()).throw(AssertionError("valid module must be reused")),
    )

    enriched, topics_by_skill, _status = youtube_transcripts.enrich_video_transcripts(
        [video],
        [{"id": "react"}],
        track=CareerTrack.WEB_DEVELOPMENT,
    )

    assert enriched[0].transcript_status == "available"
    assert enriched[0].transcript_topics == ["React components"]
    assert topics_by_skill == {"react": ["React components"]}


@pytest.mark.parametrize(
    ("track", "skill_id"),
    [
        (CareerTrack.WEB_DEVELOPMENT, "react"),
        (CareerTrack.ML_AI_ENGINEERING, "pytorch"),
    ],
)
def test_transcript_extraction_keeps_only_exactly_cited_claims(
    track,
    skill_id,
    monkeypatch,
) -> None:
    quote = (
        "We build React components with reusable state."
        if skill_id == "react"
        else "We train a PyTorch model with labeled examples."
    )
    segment = {
        "start_seconds": 12.0,
        "end_seconds": 16.0,
        "text": quote,
    }
    payload = {
        "main_topics": [
            {
                "text": "Model training with labeled examples",
                "evidence": [
                    {
                        "start_seconds": 12,
                        "end_seconds": 16,
                        "quote": quote,
                    }
                ],
            },
            {
                "text": "Fabricated topic",
                "evidence": [
                    {
                        "start_seconds": 50,
                        "end_seconds": 60,
                        "quote": "This quote is not in the transcript.",
                    }
                ],
            },
        ],
        "skills_taught": [
            {
                "skill_id": skill_id,
                "evidence": [
                    {
                        "start_seconds": 12,
                        "end_seconds": 16,
                        "quote": quote,
                    }
                ],
            },
            {
                "skill_id": "not-a-track-skill",
                "evidence": [
                    {
                        "start_seconds": 12,
                        "end_seconds": 16,
                        "quote": quote,
                    }
                ],
            },
            {
                "skill_id": "numpy",
                "evidence": [
                    {
                        "start_seconds": 12,
                        "end_seconds": 16,
                        "quote": quote,
                    }
                ],
            },
        ],
    }

    class Completion:
        def create(self, **_kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=json.dumps(payload))
                    )
                ]
            )

    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=Completion(),
        )
    )
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(
        "groq.Groq",
        lambda **_kwargs: client,
    )
    skills = [
        {"id": skill_id, "name": skill_id},
        {"id": "other-skill", "name": "Other"},
        {"id": "numpy", "name": "NumPy"},
    ]

    module = extract_learning_module(track, _video(), [segment], skills)

    assert module is not None
    assert [topic.text for topic in module.main_topics] == [
        "Model training with labeled examples"
    ]
    assert [skill.skill_id for skill in module.skills_taught] == [skill_id]
    assert module.career_track == track


def test_skill_matches_separate_explicit_prerequisites_from_taught_skills() -> None:
    segments = [
        {
            "start_seconds": 0,
            "end_seconds": 6,
            "text": "Before React, learn basic HTML, CSS, and JavaScript.",
        },
        {
            "start_seconds": 7,
            "end_seconds": 12,
            "text": "Today we train a classifier with scikit-learn.",
        },
        {
            "start_seconds": 13,
            "end_seconds": 18,
            "text": "The prerequisite is Python and Pandas.",
        },
    ]
    terms = {
        "react": {"React"},
        "html-css": {"HTML", "CSS"},
        "javascript": {"JavaScript"},
        "scikit-learn": {"scikit-learn"},
        "python": {"Python"},
        "pandas": {"Pandas"},
    }

    taught = _validated_skill_matches(
        [
            {
                "skill_id": skill_id,
                "evidence": [
                    {
                        "start_seconds": segment["start_seconds"],
                        "end_seconds": segment["end_seconds"],
                        "quote": segment["text"],
                    }
                ],
            }
            for skill_id, segment in (
                ("react", segments[0]),
                ("javascript", segments[0]),
                ("python", segments[2]),
            )
        ],
        terms,
        segments,
        category="skills_taught",
    )
    prerequisites = _validated_skill_matches(
        [],
        terms,
        segments,
        category="prerequisites",
    )

    assert [skill.skill_id for skill in taught] == ["scikit-learn"]
    assert [skill.skill_id for skill in prerequisites] == [
        "html-css",
        "javascript",
        "python",
        "pandas",
    ]


def test_groq_transcription_preserves_chunk_offsets(monkeypatch, tmp_path) -> None:
    first = tmp_path / "first.flac"
    second = tmp_path / "second.flac"
    first.write_bytes(b"audio")
    second.write_bytes(b"audio")
    calls = []

    class Transcriptions:
        def create(self, **options):
            calls.append(options)
            return SimpleNamespace(
                model_dump=lambda: {
                    "text": "spoken words",
                    "language": "en",
                    "segments": [{"start": 0.25, "end": 1.25, "text": " spoken words"}],
                }
            )

    client = SimpleNamespace(
        audio=SimpleNamespace(transcriptions=Transcriptions())
    )
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("TRANSCRIPTION_PROVIDER", "groq")
    monkeypatch.setattr("groq.Groq", lambda **_kwargs: client)

    result = transcribe_audio_chunks(
        [
            whisper_transcription.AudioChunk(first, 0),
            whisper_transcription.AudioChunk(second, 60),
        ]
    )

    assert result.text == "spoken words\nspoken words"
    assert [segment["start_seconds"] for segment in result.segments] == [0.25, 60.25]
    assert len(calls) == 2
    assert calls[0]["response_format"] == "verbose_json"
    assert calls[0]["timestamp_granularities"] == ["segment"]


def test_missing_transcription_credentials_are_an_explicit_failure(monkeypatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("TRANSCRIPTION_PROVIDER", "groq")
    with pytest.raises(TranscriptionError, match="GROQ_API_KEY"):
        transcribe_audio_chunks(
            [whisper_transcription.AudioChunk(Path("unused.flac"), 0)]
        )


def test_groq_transcription_failure_is_reported(monkeypatch, tmp_path) -> None:
    import httpx
    from groq import APIConnectionError

    audio = tmp_path / "audio.flac"
    audio.write_bytes(b"audio")

    class Transcriptions:
        def create(self, **_kwargs):
            raise APIConnectionError(request=httpx.Request("POST", "https://api.groq.com"))

    client = SimpleNamespace(
        audio=SimpleNamespace(transcriptions=Transcriptions())
    )
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("TRANSCRIPTION_PROVIDER", "groq")
    monkeypatch.setattr("groq.Groq", lambda **_kwargs: client)

    with pytest.raises(TranscriptionError, match="APIConnectionError"):
        transcribe_audio_chunks(
            [whisper_transcription.AudioChunk(audio, 0)]
        )


def test_local_whisper_provider_is_configurable_and_offsets_segments(
    monkeypatch,
    tmp_path,
) -> None:
    audio = tmp_path / "audio.flac"
    audio.write_bytes(b"audio")
    model = SimpleNamespace(
        transcribe=lambda _path, **_kwargs: {
            "text": "local words",
            "language": "en",
            "segments": [{"start": 2, "end": 4, "text": "local words"}],
        }
    )
    monkeypatch.setenv("TRANSCRIPTION_PROVIDER", "local-whisper")
    monkeypatch.setattr(
        whisper_transcription.importlib,
        "import_module",
        lambda _name: SimpleNamespace(load_model=lambda _model_name: model),
    )

    result = transcribe_audio_chunks(
        [whisper_transcription.AudioChunk(audio, 30)]
    )

    assert result.provider == "local-whisper"
    assert result.model == "base"
    assert result.segments[0]["start_seconds"] == 32


def test_ffmpeg_extracts_long_local_media_into_timestamped_chunks(tmp_path) -> None:
    source = tmp_path / "authorized.wav"
    with wave.open(str(source), "wb") as audio_file:
        audio_file.setnchannels(1)
        audio_file.setsampwidth(2)
        audio_file.setframerate(16000)
        audio_file.writeframes(struct.pack("<h", 0) * (16000 * 61))

    chunks = extract_audio_chunks(
        source,
        tmp_path / "chunks",
        authorized=True,
        chunk_seconds=60,
    )

    assert [chunk.start_seconds for chunk in chunks] == [0, 60]
    assert all(chunk.path.suffix == ".flac" for chunk in chunks)
    assert all(chunk.path.stat().st_size > 0 for chunk in chunks)


def test_audio_extraction_rejects_unconfirmed_and_remote_sources(tmp_path) -> None:
    with pytest.raises(AudioExtractionError, match="authorized"):
        extract_audio_chunks(
            "https://youtube.com/watch?v=abcdefghijk",
            tmp_path,
            authorized=False,
        )
    with pytest.raises(AudioExtractionError, match="Remote media"):
        extract_audio_chunks(
            "https://youtube.com/watch?v=abcdefghijk",
            tmp_path,
            authorized=True,
        )
