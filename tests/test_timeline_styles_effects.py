from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.effects import EffectDecision, ffmpeg_video_filters, make_effect_decision, validate_effect_decisions
from engine.promo_render import render_promo
from engine.styles import build_style_system, contrast_ratio
from engine.timeline import EditCommand, Timeline, TimelineClip
from engine.transcribe import write_overlay_srt


def _timeline():
    return Timeline.for_single_source_clip(
        project_id="demo", source_id="input.mp4", source_duration=12,
        start=2, end=8, evidence_refs=["transcript:1"],
    )


def test_timeline_clip_ranges_and_source_bounds_are_validated():
    with pytest.raises(ValueError, match="Timeline duration"):
        TimelineClip("x", "input", 1, 5, 0, 3).validate()
    timeline = _timeline()
    timeline.tracks[0].clips[0].source_end = 15
    with pytest.raises(ValueError, match="exceeds source duration"):
        timeline.validate()


def test_timeline_edit_command_can_be_applied_and_reversed():
    timeline = _timeline()
    original = timeline.to_dict()
    replacement = TimelineClip(
        "video-1", "input.mp4", 3, 8, 0, 5,
        crop={"mode": "fill"}, evidence_refs=["scene:4"],
    )
    updated, command = EditCommand.replace_clip(timeline, "video-1", replacement, reason="tighten hook")
    assert command.apply(timeline).to_dict() == updated.to_dict()
    assert command.reverse(updated).to_dict() == original


def test_timeline_rejects_unsupported_speed_for_duration_contract():
    timeline = _timeline()
    timeline.tracks[0].clips[0].speed = 2
    with pytest.raises(ValueError, match="Timeline duration"):
        timeline.validate()


def test_default_styles_pass_text_outline_contrast_and_overlay_avoids_captions():
    style = build_style_system()
    assert contrast_ratio(style.caption_color, style.caption_outline) >= 4.5
    assert contrast_ratio(style.overlay_color, style.overlay_background) >= 4.5
    assert style.overlay_position == "top_safe"
    style.caption_position = "top_safe"
    assert style.overlay_position == "bottom_safe"
    assert "Alignment=8" in style.subtitle_force_style(320, 568)
    assert "Alignment=2" in style.subtitle_force_style(320, 568, overlay=True)


def test_style_config_rejects_low_contrast_and_unknown_filter_fields():
    with pytest.raises(ValueError, match="contrast"):
        build_style_system(config={"caption_color": "#FFFFFF", "caption_outline": "#EEEEEE"})
    with pytest.raises(ValueError, match="Unsupported style config keys"):
        build_style_system(config={"ffmpeg_filter": "noise=alls=100"})


def test_style_validates_font_safety_and_applies_configured_safe_margins():
    with pytest.raises(ValueError, match="Font family contains unsupported characters"):
        build_style_system(config={"arabic_font": "Noto Sans Arabic,Outline=99"})
    with pytest.raises(ValueError, match="safe_margins"):
        build_style_system(config={"safe_margins": {"horizontal": -1}})
    style = build_style_system(config={"safe_margins": {"horizontal": 60, "vertical": 80}})
    force_style = style.subtitle_force_style(1080, 1080)
    assert "MarginL=60" in force_style
    assert "MarginV=80" in force_style


def test_category_accent_and_brand_logo_policy_are_applied():
    style = build_style_system("cinematic", {"logo_policy": {"position": "bottom_left", "opacity": 0.5}}, category="gaming")
    assert style.palette["accent"] == "#63E6BE"
    assert style.logo_policy["position"] == "bottom_left"
    assert style.logo_policy["opacity"] == 0.5


def test_effect_decision_rejects_unknown_active_effect_and_none_fallback():
    with pytest.raises(ValueError, match="Unknown effect_id"):
        EffectDecision("user_filter", action="apply", target_track_id="video", provenance="user").validate()
    with pytest.raises(ValueError, match="Disabled effects"):
        EffectDecision("none", action="skip", fallback="fade", reason="off").validate()


def test_effects_cannot_target_non_video_tracks_and_filters_are_allowlisted():
    decision = EffectDecision("fade", action="apply", target_track_id="captions", provenance="user")
    with pytest.raises(ValueError, match="non-video"):
        validate_effect_decisions([decision], {"captions": "caption"})
    filters = ffmpeg_video_filters([make_effect_decision("fade")], 1.2)
    assert filters == ["fade=t=in:st=0:d=0.250", "fade=t=out:st=0.950:d=0.250"]
    assert not any(";" in item for item in filters)


def test_renderer_rejects_unknown_active_effect_from_timeline():
    timeline = _timeline()
    timeline.effect_decisions = [{
        "effect_id": "raw_filter", "action": "apply", "intensity": 1,
        "target_track_id": "video", "evidence_refs": [], "provenance": "test",
        "fallback": "none", "reason": "",
    }]
    with pytest.raises(ValueError, match="Unknown effect_id"):
        render_promo("unused.mp4", "unused-out.mp4", 2, 8, timeline=timeline)


def test_renderer_rejects_effect_targeted_at_caption_track(tmp_path: Path):
    timeline = Timeline.for_single_source_clip(
        project_id="demo", source_id="input.mp4", source_duration=12,
        start=2, end=8, include_captions=True,
    )
    timeline.effect_decisions = [EffectDecision(
        "fade", action="apply", target_track_id="captions", provenance="test"
    ).to_dict()]
    captions = tmp_path / "captions.srt"
    captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")
    with pytest.raises(ValueError, match="non-video track"):
        render_promo("unused.mp4", "unused-out.mp4", 2, 8,
                     captions_path=captions, timeline=timeline)


def test_renderer_rejects_transition_on_unimplemented_caption_track():
    timeline = Timeline.for_single_source_clip(
        project_id="demo", source_id="input.mp4", source_duration=12,
        start=2, end=8, include_captions=True,
    )
    timeline.tracks[1].clips[0].transitions_in = [{"type": "cross_dissolve"}]
    with pytest.raises(ValueError, match="transitions to non-video"):
        render_promo("unused.mp4", "unused-out.mp4", 2, 8,
                     captions_path="captions.srt", timeline=timeline)


def test_renderer_rejects_non_1x_speed_on_caption_track(tmp_path: Path):
    timeline = Timeline.for_single_source_clip(
        project_id="demo", source_id="input.mp4", source_duration=12,
        start=2, end=8, include_captions=True,
    )
    caption_clip = timeline.tracks[1].clips[0]
    caption_clip.source_end = 5
    caption_clip.speed = 0.5
    captions = tmp_path / "captions.srt"
    captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")
    with pytest.raises(ValueError, match="non-1x Timeline speed"):
        render_promo("unused.mp4", "unused-out.mp4", 2, 8,
                     captions_path=captions, timeline=timeline)


def test_timeline_overlay_clip_duration_is_capped_to_sidecar_duration():
    timeline = Timeline.for_single_source_clip(
        project_id="demo", source_id="input.mp4", source_duration=12,
        start=2, end=8, include_overlay=True,
    )
    overlay = next(track for track in timeline.tracks if track.kind == "overlay")
    assert overlay.clips[0].timeline_end == 3.0
    short = Timeline.for_single_source_clip(
        project_id="demo", source_id="input.mp4", source_duration=12,
        start=2, end=2.6, include_overlay=True,
    )
    short_overlay = next(track for track in short.tracks if track.kind == "overlay")
    assert short_overlay.clips[0].timeline_end <= 0.6


def test_renderer_requires_sidecar_to_match_timeline_tracks():
    timeline = Timeline.for_single_source_clip(
        project_id="demo", source_id="input.mp4", source_duration=12,
        start=2, end=8, include_captions=True,
    )
    with pytest.raises(ValueError, match="Caption sidecar presence"):
        render_promo("unused.mp4", "unused-out.mp4", 2, 8, timeline=timeline)


@pytest.mark.parametrize("duration", [4.0, 0.6, 0.2])
def test_overlay_srt_stays_within_actual_clip_duration(tmp_path: Path, duration: float):
    path = write_overlay_srt("كلمة مثبتة", duration, tmp_path / "overlay.srt")
    content = path.read_text(encoding="utf-8")
    if duration >= 0.2:
        assert "-->" in content
        end = content.split(" --> ", 1)[1].splitlines()[0]
        hh, mm, rest = end.split(":")
        seconds, milliseconds = rest.split(",")
        value = int(hh) * 3600 + int(mm) * 60 + int(seconds) + int(milliseconds) / 1000
        assert value <= duration + 0.001
        assert value > 0


def test_schema_contracts_match_serialized_runtime_objects():
    jsonschema = pytest.importorskip("jsonschema")
    root = Path(__file__).parents[1]
    timeline_schema = json.loads((root / "schemas/timeline.schema.json").read_text(encoding="utf-8"))
    style_schema = json.loads((root / "schemas/style_system.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(timeline_schema)
    jsonschema.Draft202012Validator.check_schema(style_schema)
    jsonschema.validate(_timeline().to_dict(), timeline_schema)
    jsonschema.validate(build_style_system().to_dict(), style_schema)
