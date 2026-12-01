import json
import shutil
from pathlib import Path

from engine.media import MediaInfo
import engine.pipeline as pipeline
from core.council import AgentProposal, convene_council


def _clip(start, end, title):
    return {
        "start": start, "end": end, "title": title, "hook": f"{title} opening",
        "reason": f"Evidence supports {title.lower()}.", "overlay_text": "كرت شاشة", "keywords": ["كرت شاشة"],
        "status": "planned",
    }


def test_pipeline_renders_independent_director_edits_and_exact_full_original(tmp_path: Path, monkeypatch):
    source = tmp_path / "sample.mp4"
    source.write_bytes(b"original-fixture-bytes")
    info = MediaInfo(
        path=str(source), duration_seconds=90.0, width=640, height=360,
        fps=30.0, video_codec="h264", audio_codec="aac",
        format_name="mp4", size_bytes=22,
    )
    monkeypatch.setattr(pipeline, "probe_media", lambda _path: info)

    def write_manifest(_info, output_dir, _resolution, _platforms):
        path = Path(output_dir) / "processing_manifest.json"
        path.write_text("{}", encoding="utf-8")
        return path

    def create_output(_input, output, *_args, **_kwargs):
        path = Path(output)
        path.write_bytes(b"rendered")
        return path

    monkeypatch.setattr(pipeline, "write_manifest", write_manifest)
    monkeypatch.setattr(pipeline, "detect_silences", lambda _path: [])
    monkeypatch.setattr(pipeline, "render_without_silence", create_output)
    monkeypatch.setattr(pipeline, "render_platform", create_output)
    monkeypatch.setattr(
        pipeline, "analyze_video_scenes",
        lambda *_args, **_kwargs: ([{"index": 0, "start": 0, "end": 90, "visual": {"source": "vision_model", "summary": "a gaming PC"}}], []),
    )
    rendered_timelines = {}

    def render_short(_input, output, start, end, **kwargs):
        rendered_timelines[Path(output).stem] = kwargs["timeline"]
        return create_output(_input, output, start, end)

    monkeypatch.setattr(pipeline, "render_promo", render_short)
    monkeypatch.setattr(
        pipeline, "build_director_plan",
        lambda *_args, **_kwargs: {
            "version": 2,
            "duration": 90.0,
            "story_summary": "A concise gaming demonstration.",
            "content_profiles": ["Gaming"],
            "spoken_language": "ar",
            "keep_ranges": [{"start": 0.0, "end": 90.0, "reason": "contains the point"}],
            "remove_ranges": [],
            "scene_order": [0],
            "output_plans": {
                "promo_hook": _clip(0.0, 10.0, "The hook"),
                "promo": _clip(15.0, 35.0, "The promo"),
                "story": _clip(40.0, 70.0, "The story"),
                "full_original": _clip(0.0, 90.0, "Full original"),
            },
            "promo_candidates": [],
            "promo_render_decisions_applied": True,
            "longform_render_decisions_applied": False,
        },
    )

    def fake_council(graph, *, project_id, model):
        return convene_council([
            AgentProposal(
                proposal_id="integration-hook", role="Hook Writer", area="title",
                title="Evidence-backed hook", payload={"title": "The hook"},
                evidence_refs=[graph.scenes[0]["ref_id"]], evidence_hash=graph.graph_hash,
                confidence=0.8,
            ),
        ], graph, project_id=project_id)

    monkeypatch.setattr(pipeline, "generate_council_report", fake_council)

    report = pipeline.process_video(
        str(source), str(tmp_path / "out"), ["youtube"],
        analyze_scenes=True, use_director=True, use_council=True, shorts_count=1,
        visual_effect="fade",
    )
    plan_path = Path(report["director_plan"])
    saved_plan = json.loads(plan_path.read_text(encoding="utf-8"))
    output_plan = json.loads(Path(report["four_output_plan"]).read_text(encoding="utf-8"))
    evidence = json.loads(Path(report["evidence_graph"]).read_text(encoding="utf-8"))
    council = json.loads(Path(report["council_report"]).read_text(encoding="utf-8"))
    audio_plan = json.loads(Path(report["audio_plan"]).read_text(encoding="utf-8"))
    saved_timeline = json.loads((tmp_path / "out" / "sample.promo.timeline.json").read_text(encoding="utf-8"))

    assert plan_path.name == "director_plan.json"
    assert saved_plan["story_summary"] == "A concise gaming demonstration."
    assert report["director_render_decisions_applied"] is True
    assert report["director_longform_render_decisions_applied"] is False
    assert {"promo_hook", "promo", "story", "full_original"}.issubset(report["outputs"])
    assert Path(report["outputs"]["promo_hook"]).is_file()
    assert Path(report["outputs"]["promo"]).is_file()
    assert Path(report["outputs"]["story"]).is_file()
    assert Path(report["outputs"]["full_original"]).read_bytes() == source.read_bytes()
    assert set(rendered_timelines) == {"sample.promo_hook", "sample.promo", "sample.story"}
    assert saved_timeline["tracks"][0]["kind"] == "video"
    assert saved_timeline["effect_decisions"][0]["effect_id"] == "fade"
    assert rendered_timelines["sample.promo"].duration == 20.0
    assert not list((tmp_path / "out").glob("*.pdf"))
    assert output_plan["outputs"]["promo"]["status"] == "rendered"
    assert Path(report["evidence_lab"]).is_file()
    assert evidence["graph_hash"] == saved_plan["evidence_hash"]
    assert saved_plan["output_plans"]["promo"]["evidence_refs"] == [evidence["scenes"][0]["ref_id"]]
    assert output_plan["outputs"]["promo"]["evidence_refs"] == [evidence["scenes"][0]["ref_id"]]
    assert council["project_id"] == source.stem
    assert council["evidence_hash"] == evidence["graph_hash"]
    assert council["decisions"][0]["status"] == "needs_review"
    assert audio_plan["separation_status"] == "mixed_source"
    assert Path(report["caption_review"]).is_file()


def test_unreviewed_translated_captions_are_not_passed_to_platform_render(tmp_path: Path, monkeypatch):
    source = tmp_path / "speech.mp4"
    source.write_bytes(b"source")
    info = MediaInfo(
        path=str(source), duration_seconds=10.0, width=640, height=360,
        fps=25.0, video_codec="h264", audio_codec="aac", format_name="mp4",
        size_bytes=6, audio_stream_count=1,
    )
    monkeypatch.setattr(pipeline, "probe_media", lambda _path: info)
    monkeypatch.setattr(
        pipeline, "write_manifest",
        lambda _info, out, _resolution, _platforms: Path(out) / "manifest.json",
    )
    monkeypatch.setattr(pipeline, "detect_silences", lambda _path: [])
    monkeypatch.setattr(pipeline, "render_without_silence", lambda _src, out, *_args: Path(out).write_bytes(b"clean"))
    rendered_subtitles = []

    def render_platform(_source, output, *_args, subtitle_path=None, **_kwargs):
        rendered_subtitles.append(subtitle_path)
        Path(output).write_bytes(b"platform")

    monkeypatch.setattr(pipeline, "render_platform", render_platform)
    monkeypatch.setattr(pipeline, "check_outputs", lambda *_args: {"ok": True})

    def fake_transcribe(_source, out, *_args, **_kwargs):
        transcript = Path(out) / "transcript.json"
        transcript.write_text(json.dumps({
            "language": "en", "segments": [{"start": 0.0, "end": 2.0, "text": "Hello"}],
        }), encoding="utf-8")
        original_srt = Path(out) / "original.srt"
        original_srt.write_text("", encoding="utf-8")
        return original_srt, transcript

    monkeypatch.setattr(pipeline, "transcribe_to_srt", fake_transcribe)
    monkeypatch.setattr(pipeline, "prepare_caption_rows", lambda rows, *_args, **_kwargs: [{
        **rows[0], "text": "مرحبا", "source_text": "Hello", "translated_text": "مرحبا",
        "target_language": "ar", "translation_review_status": "needs_review",
        "review_flags": ["machine_translation_requires_human_review"],
    }])
    monkeypatch.setattr(
        pipeline, "write_kept_srt",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("unapproved captions must not be retimed for rendering")),
    )

    report = pipeline.process_video(
        str(source), str(tmp_path / "out"), ["youtube"], transcribe=True,
        caption_language="ar",
    )

    assert rendered_subtitles == [None]
    assert any("captions_not_burned" in warning for warning in report["warnings"])
    assert "full_original" in report["outputs"]
    assert Path(report["outputs"]["full_original"]).read_bytes() == source.read_bytes()
