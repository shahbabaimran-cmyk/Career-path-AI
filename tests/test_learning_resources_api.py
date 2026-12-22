from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import agent_api
from app.agent_schemas import (
    CareerTrack,
    LearningModule,
    TranscriptCitation,
    TranscriptSkillMatch,
)
from app.main import app
from services.market.whisper_transcription import TranscriptionResult


def _module(track=CareerTrack.WEB_DEVELOPMENT):
    evidence = [
        TranscriptCitation(
            start_seconds=1,
            end_seconds=3,
            quote="React state and components",
        )
    ]
    return LearningModule(
        module_id="46d82b4e-71e2-4c28-9ce9-965e353127dc",
        career_track=track,
        video_id="abcdefghijk",
        video_title="React fundamentals",
        video_url="https://www.youtube.com/watch?v=abcdefghijk",
        skills_taught=[TranscriptSkillMatch(skill_id="react", evidence=evidence)],
    )


def test_learning_resources_rank_market_and_assessment_gaps(monkeypatch) -> None:
    module = _module()
    profile = SimpleNamespace(
        youtube_videos=[],
        skills=[
            SimpleNamespace(
                skill_id="react",
                demand_frequency_percent=50,
            )
        ]
    )
    assessment = SimpleNamespace(
        career_track=CareerTrack.WEB_DEVELOPMENT,
        skills=[SimpleNamespace(skill_id="react", assessed_level="intermediate")],
    )
    monkeypatch.setattr(agent_api, "get_cached_market_profile", lambda _track: profile)
    monkeypatch.setattr(agent_api, "list_video_statuses", lambda _track: [])
    monkeypatch.setattr(agent_api, "list_learning_modules", lambda _track: [module])
    monkeypatch.setattr(agent_api, "get_assessment_report", lambda _assessment_id: assessment)

    response = agent_api.learning_resources(
        CareerTrack.WEB_DEVELOPMENT,
        "46d82b4e-71e2-4c28-9ce9-965e353127dc",
    )

    assert response.modules[0].relevance_score == 0.45


def test_authorized_upload_runs_audio_transcription_and_module_extraction(
    monkeypatch,
) -> None:
    saved = {}
    module = _module()
    statuses = []
    record = {
        "video_id": "abcdefghijk",
        "title": module.video_title,
        "channel": "Example",
        "video_url": module.video_url,
        "published_text": None,
        "description": None,
        "transcript_text": None,
    }

    monkeypatch.setattr(agent_api, "get_transcript", lambda *_: record)
    monkeypatch.setattr(
        agent_api,
        "save_status",
        lambda _track, _video, **values: statuses.append(values),
    )
    monkeypatch.setattr(agent_api, "get_cached_market_profile", lambda _track: None)
    monkeypatch.setattr(
        agent_api,
        "list_video_statuses",
        lambda _track: [
            {
                **record,
                "status": "available",
                "language": "en",
                "source": "authorized_upload",
                "error": None,
                "extraction_error": None,
            }
        ],
    )
    monkeypatch.setattr(agent_api, "list_learning_modules", lambda _track: [module])

    def fake_extract_audio(source_path, output_dir, *, authorized):
        assert authorized is True
        assert source_path.is_file()
        output_dir.mkdir(parents=True, exist_ok=True)
        audio = output_dir / "audio-0000.flac"
        audio.write_bytes(b"test audio")
        return [SimpleNamespace(path=audio, start_seconds=0)]

    monkeypatch.setattr(agent_api, "extract_audio_chunks", fake_extract_audio)
    monkeypatch.setattr(
        agent_api,
        "transcribe_audio_chunks",
        lambda _chunks: TranscriptionResult(
            text="React state and components",
            language="en",
            segments=[
                {
                    "start_seconds": 1.0,
                    "end_seconds": 3.0,
                    "text": "React state and components",
                }
            ],
            provider="groq",
            model="whisper-large-v3-turbo",
        ),
    )
    monkeypatch.setattr(
        agent_api,
        "save_transcript",
        lambda _track, _video, **values: saved.update(values),
    )
    monkeypatch.setattr(
        agent_api,
        "extract_learning_module",
        lambda *_args: module,
    )
    monkeypatch.setattr(agent_api, "save_learning_modules", lambda *_: None)

    response = TestClient(app).post(
        "/api/agents/learning-resources/web_development/abcdefghijk/transcribe",
        data={"authorized": "true"},
        files={"media": ("lesson.wav", b"authorized local audio", "audio/wav")},
    )

    assert response.status_code == 200
    assert response.json()["modules"][0]["video_id"] == "abcdefghijk"
    assert saved["source"] == "authorized_upload"
    assert saved["transcript_text"] == "React state and components"
    assert saved["provider"] == "groq"
    assert len(saved["media_sha256"]) == 64
    assert statuses == [{"status": "transcribing"}]


def test_upload_requires_authorization_before_processing(monkeypatch) -> None:
    record = {
        "video_id": "abcdefghijk",
        "title": "React fundamentals",
        "channel": "Example",
        "video_url": "https://www.youtube.com/watch?v=abcdefghijk",
        "published_text": None,
        "description": None,
        "transcript_text": None,
    }
    monkeypatch.setattr(agent_api, "get_transcript", lambda *_: record)
    monkeypatch.setattr(
        agent_api,
        "extract_audio_chunks",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("unauthorized upload must not reach FFmpeg")
        ),
    )

    response = TestClient(app).post(
        "/api/agents/learning-resources/web_development/abcdefghijk/transcribe",
        data={"authorized": "false"},
        files={"media": ("lesson.wav", b"media", "audio/wav")},
    )

    assert response.status_code == 422
    assert "Confirm you are authorized" in response.json()["detail"]
