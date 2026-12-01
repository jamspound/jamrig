from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from engine.cover_design import (
    CoverCandidate,
    generate_cover_candidates,
    render_cover_draft,
    score_cover_candidate,
)
from core.evidence import build_evidence_graph


def sample_candidate(**overrides):
    values = {
        "cover_id": "cover_test",
        "frame_time": 1.25,
        "headline": "لحظة حاسمة في المباراة",
        "supporting_text": "هدف في الدقيقة الأخيرة",
        "layout": "right_text",
        "palette": {"background": "#111827", "text": "#FFFFFF", "accent": "#67E8F9"},
        "font_ar": "Noto Sans Arabic",
        "readability_score": 0.8,
        "curiosity_score": 0.6,
        "truthfulness_score": 0.9,
        "subject_clarity_score": 0.7,
        "brand_fit_score": 0.5,
        "evidence_refs": ["scene:1", "transcript:1"],
        "text_evidence_refs": {"headline": ["scene:1"], "supporting_text": ["transcript:1"]},
    }
    values.update(overrides)
    return CoverCandidate(**values)


def test_cover_score_uses_specified_five_weights_and_normalized_scale():
    candidate = sample_candidate(
        readability_score=1.0, truthfulness_score=0.5, subject_clarity_score=0.25,
        brand_fit_score=0.0, curiosity_score=0.8,
    )
    expected = 1.0 * 0.35 + 0.5 * 0.30 + 0.25 * 0.20 + 0.0 * 0.10 + 0.8 * 0.05
    assert score_cover_candidate(candidate) == pytest.approx(expected)
    assert 0 <= score_cover_candidate(candidate) <= 1


def test_candidates_are_derived_from_evidence_and_unapproved_by_default():
    evidence = [
        {"ref_id": "transcript:a", "start": 2.0, "text": "فاز الفريق بالمباراة في اللحظة الأخيرة."},
        {"ref_id": "scene:b", "start": 3.5, "summary": "تسديدة قوية ثم احتفال اللاعبين."},
    ]
    candidates = generate_cover_candidates(evidence, count=4)
    assert len(candidates) == 4
    assert all(not item.user_approved for item in candidates)
    for item in candidates:
        item.validate()
        assert any(row.get("text", row.get("summary", "")).startswith(item.headline) for row in evidence)
        assert item.text_evidence_refs["headline"]
        assert item.text_evidence_refs["headline"][0] in item.evidence_refs
        assert item.text_evidence_refs.get("supporting_text", [])
        assert item.user_approved is False


def test_generator_accepts_validated_evidence_graph():
    graph = build_evidence_graph({}, [{"start": 1, "end": 2, "text": "شرح واضح للتجربة."}])
    candidates = generate_cover_candidates(graph)
    assert len(candidates) == 3
    assert candidates[0].evidence_refs == [graph.transcript_segments[0]["ref_id"]]


def test_empty_or_nontext_evidence_returns_no_candidates():
    assert generate_cover_candidates(None) == []
    assert generate_cover_candidates([]) == []
    assert generate_cover_candidates([{"ref_id": "scene:1", "summary": "  "}]) == []


def test_generated_text_must_have_explicit_evidence_association():
    candidate = sample_candidate(text_evidence_refs={"headline": ["scene:1"]})
    candidate.supporting_text = "غير مسند"
    with pytest.raises(ValueError, match="supporting_text.*associated"):
        candidate.validate()


def test_candidate_validation_rejects_invalid_scores_layout_and_approval_type():
    with pytest.raises(ValueError, match="readability_score"):
        sample_candidate(readability_score=1.1).validate()
    with pytest.raises(ValueError, match="layout"):
        sample_candidate(layout="arbitrary-filter-value").validate()
    with pytest.raises(ValueError, match="user_approved"):
        sample_candidate(user_approved="yes").validate()


def test_candidate_schema_declares_fields_scores_grounding_and_unapproved_default():
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "cover.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert {"cover_id", "frame_time", "headline", "supporting_text", "layout", "palette", "font_ar", "evidence_refs", "text_evidence_refs", "user_approved"}.issubset(schema["required"])
    assert schema["properties"]["user_approved"]["default"] is False
    for name in ("readability_score", "truthfulness_score", "subject_clarity_score", "brand_fit_score", "curiosity_score"):
        assert schema["properties"][name]["$ref"] == "#/$defs/score"


def test_renderer_uses_supplied_image_and_writes_bounded_png_draft(tmp_path):
    from PIL import Image

    source = tmp_path / "source.png"
    Image.new("RGB", (640, 360), (70, 90, 120)).save(source)
    output_dir = tmp_path / "drafts"
    candidate = sample_candidate()
    result = render_cover_draft(candidate, output_dir=output_dir, image_path=source, width=640, height=360)
    assert result == output_dir.resolve() / "cover_test.png"
    with Image.open(result) as draft:
        assert draft.format == "PNG"
        assert draft.size == (640, 360)
    assert candidate.user_approved is False
    assert not list(output_dir.glob("jamrig-cover-frame-*.png"))


def test_renderer_extracts_video_still_with_ffmpeg_using_safe_argument_list(tmp_path):
    from PIL import Image

    video = tmp_path / "source.mp4"
    video.write_bytes(b"test-video-placeholder")
    output_dir = tmp_path / "drafts"

    def fake_run(command, **kwargs):
        assert isinstance(command, list)
        assert "-ss" in command
        assert "1.250" in command
        assert kwargs["timeout"] > 0
        Image.new("RGB", (320, 180), (20, 40, 60)).save(command[-1])
        return SimpleNamespace(returncode=0, stderr="")

    with patch("engine.cover_design.subprocess.run", side_effect=fake_run) as mocked:
        result = render_cover_draft(sample_candidate(), output_dir=output_dir, video_path=video, ffmpeg_binary="/usr/bin/ffmpeg", width=640, height=360)
    assert result.is_file()
    mocked.assert_called_once()
    assert not list(output_dir.glob("jamrig-cover-frame-*.png"))


def test_renderer_rejects_missing_or_ambiguous_sources_and_unsafe_dimensions(tmp_path):
    candidate = sample_candidate()
    with pytest.raises(ValueError, match="exactly one"):
        render_cover_draft(candidate, output_dir=tmp_path)
    with pytest.raises(ValueError, match="exactly one"):
        render_cover_draft(candidate, output_dir=tmp_path, image_path="image.png", video_path="clip.mp4")
    with pytest.raises(ValueError, match="width"):
        render_cover_draft(candidate, output_dir=tmp_path, image_path="image.png", width=5000)


def test_candidate_ids_cannot_escape_output_directory(tmp_path):
    candidate = sample_candidate(cover_id="../escape")
    with pytest.raises(ValueError, match="cover_id"):
        candidate.validate()
