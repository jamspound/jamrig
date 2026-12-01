from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Callable

from engine.audio_censor import CENSOR_SOUNDS, find_censor_ranges, render_censored_source
from engine.audio_plan import build_audio_plan, write_audio_plan
from engine.council import generate_council_report
from core.council import write_council_report
from engine.director import build_director_plan
from engine.dubbing import render_dubbed_source, synthesize_segments
from engine.brain_report import build_brain_report, write_brain_report
from engine.creative_profiles import detect_profiles
from core.evidence import attach_plan_evidence_refs, build_evidence_graph, write_evidence_graph, write_evidence_html
from engine.library import infer_categories, load_library
from engine.media import probe_media, write_manifest
from engine.project_memory import ProjectMemory
from engine.promo_render import render_promo
from engine.quality import check_outputs
from engine.output_planner import OUTPUT_TYPES, plan_four_outputs
from engine.effects import make_effect_decision
from engine.cover_design import generate_cover_candidates, render_cover_draft, score_cover_candidate
from engine.publishing import build_platform_packages
from engine.seo import generate_seo_proposals
from engine.styles import build_style_system, resolve_font
from engine.render import _keep_ranges, detect_silences, render_platform, render_without_silence
from engine.timeline import Timeline
from engine.understanding import analyze_video_scenes
from engine.transcribe import transcribe_to_srt, write_clip_srt, write_kept_srt, write_overlay_srt
from engine.translation import DEFAULT_TRANSLATION_MODEL, prepare_caption_rows, translate_segments, write_transcript_srt
from engine.typography import apply_caption_reviews, build_subtitle_cues, caption_review_blockers, write_caption_review
from engine.vision import VisionAnalyzer


ProgressCallback = Callable[[int, str], None]


def _load_transcript(path: Path | None) -> list[dict]:
    if not path or not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("segments", []) if isinstance(data, dict) else []
    except (OSError, ValueError):
        return []


def _load_transcript_metadata(path: Path | None) -> dict:
    if not path or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _spoken_language(transcript: list[dict], detected: str = "unknown") -> str:
    text = " ".join(str(row.get("text", "")) for row in transcript if isinstance(row, dict))
    arabic_letters = sum("\u0600" <= char <= "\u06ff" for char in text)
    latin_letters = sum(char.isascii() and char.isalpha() for char in text)
    if arabic_letters >= 4 and latin_letters >= 4:
        return "mixed"
    if arabic_letters >= 4:
        return "ar"
    if latin_letters >= 4:
        return "en"
    return detected if detected in {"ar", "en", "mixed"} else "unknown"


def _copy_full_original(source: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() != destination.resolve():
        shutil.copy2(source, destination)
    return destination


def process_video(
    input_path: str,
    output_dir: str,
    platforms: list[str],
    resolution: str = "1080p",
    transcribe: bool = False,
    whisper_model: str = "large-v3-turbo",
    analyze_scenes: bool = False,
    shorts_count: int = 3,
    vision_base_url: str | None = None,
    vision_model: str | None = None,
    progress_callback: ProgressCallback | None = None,
    use_director: bool = False,
    director_model: str = "deepseek-r1:8b",
    profile: str | None = None,
    spoken_language: str = "auto",
    logo_path: str | None = None,
    jingle_path: str | None = None,
    caption_language: str = "source",
    dub_language: str = "none",
    translation_model: str = DEFAULT_TRANSLATION_MODEL,
    censor_sound: str = "none",
    censor_words: list[str] | None = None,
    use_council: bool = False,
    council_model: str = "deepseek-r1:8b",
    caption_review_file: str | None = None,
    dub_review_file: str | None = None,
    visual_style: str = "default",
    style_config: str | None = None,
    visual_effect: str = "none",
) -> dict:
    def report_progress(value: int, stage: str) -> None:
        if progress_callback is not None:
            progress_callback(value, stage)

    source = Path(input_path).resolve()
    destination = Path(output_dir).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    if caption_language not in {"source", "ar", "en", "bilingual"}:
        raise ValueError("caption_language must be source, ar, en, or bilingual")
    if dub_language not in {"none", "ar", "en"}:
        raise ValueError("dub_language must be none, ar, or en")
    if censor_sound not in CENSOR_SOUNDS:
        raise ValueError(f"censor_sound must be one of {', '.join(CENSOR_SOUNDS)}")
    # Validate visual choices before analysis or rendering can create partial outputs.
    style_config_data = None
    if style_config:
        style_config_data = json.loads(Path(style_config).expanduser().read_text(encoding="utf-8"))
        if not isinstance(style_config_data, dict):
            raise ValueError("--style-config must point to a JSON object")
    build_style_system(visual_style, style_config_data)
    default_effect = make_effect_decision(visual_effect)
    transcribe = transcribe or caption_language != "source" or dub_language != "none" or censor_sound != "none"
    for label, media_path in (("logo", logo_path), ("jingle", jingle_path)):
        if media_path and not Path(media_path).expanduser().is_file():
            raise FileNotFoundError(f"Configured {label} file does not exist: {media_path}")
    logo_path = str(Path(logo_path).expanduser().resolve()) if logo_path else None
    jingle_path = str(Path(jingle_path).expanduser().resolve()) if jingle_path else None

    report_progress(3, "probe")
    info = probe_media(source)
    if censor_sound != "none" and not info.audio_codec:
        raise ValueError("Audio censoring needs a source video with an audio track.")
    report_progress(8, "manifest")
    manifest = write_manifest(info, destination, resolution, platforms)
    srt = None
    transcript = None
    transcription_meta: dict = {}
    transcribe_error = None
    warnings: list[str] = []
    audio_stream_count = int(getattr(info, "audio_stream_count", 0) or (1 if info.audio_codec else 0))
    audio_plan = build_audio_plan(audio_stream_count, dubbing_enabled=False)
    audio_plan_path = write_audio_plan(audio_plan, destination / "audio_plan.json")
    warnings.extend(audio_plan.warnings)
    if transcribe:
        report_progress(15, "transcribe")
        try:
            # Whisper auto-detects the speech; captions retain the original spoken words/script.
            srt, transcript = transcribe_to_srt(source, destination, whisper_model, language="auto")
            transcription_meta = _load_transcript_metadata(transcript)
            if transcription_meta.get("fallback_reason"):
                warnings.append(
                    "whisper_cpu_fallback: CUDA could not be initialized; transcript metadata contains the reason"
                )
        except RuntimeError as exc:
            warnings.append(str(exc))
            transcribe_error = str(exc)
    transcript_rows = _load_transcript(transcript)
    if not transcript_rows and (
        caption_language != "source" or dub_language != "none" or censor_sound != "none"
    ):
        raise RuntimeError("No speech transcript was produced; translation, dubbing, or audio censoring cannot continue." + (" Reason: " + transcribe_error if transcribe_error else " (Whisper returned no speech segments)"))
    caption_rows = (
        prepare_caption_rows(transcript_rows, caption_language, model=translation_model)
        if transcript_rows else []
    )
    caption_target = caption_language if caption_language in {"ar", "en", "bilingual"} else None
    caption_cues = build_subtitle_cues(
        transcript_rows, caption_rows if caption_language != "source" else None,
        source_language=str(transcription_meta.get("language") or "unknown"),
        target_language=caption_target,
    )
    if caption_review_file:
        caption_cues = apply_caption_reviews(caption_cues, caption_review_file)
        for row, cue in zip(caption_rows, caption_cues):
            row["text"] = cue.display_text
            row["translated_text"] = cue.translation
            row["translation_review_status"] = cue.review_status
            row["reviewed_by"] = cue.reviewed_by
            row["review_note"] = cue.review_note
    caption_review_path = write_caption_review(caption_cues, destination / "caption_review.json")
    caption_blockers = caption_review_blockers(caption_cues)
    caption_render_allowed = not caption_blockers
    if caption_language != "source" and caption_blockers:
        warnings.append("captions_not_burned: translated caption candidates require human review; see caption_review.json")
    if caption_rows:
        srt = write_transcript_srt(caption_rows, destination / f"{source.stem}.captions.srt")
    render_source = source
    dubbed_work_path: Path | None = None
    dub_review_path: Path | None = None
    censored_work_path: Path | None = None
    if dub_language != "none":
        report_progress(20, "translation")
        dub_rows = (
            caption_rows if caption_language == dub_language and caption_rows
            else translate_segments(transcript_rows, dub_language, model=translation_model)
        )
        dub_cues = build_subtitle_cues(
            transcript_rows, dub_rows, source_language=str(transcription_meta.get("language") or "unknown"),
            target_language=dub_language,
        )
        if dub_review_file:
            dub_cues = apply_caption_reviews(dub_cues, dub_review_file)
            for row, cue in zip(dub_rows, dub_cues):
                row["text"] = cue.display_text
                row["translated_text"] = cue.translation
                row["translation_review_status"] = cue.review_status
                row["reviewed_by"] = cue.reviewed_by
                row["review_note"] = cue.review_note
        dub_review_path = write_caption_review(dub_cues, destination / "dub_review.json")
        if caption_review_blockers(dub_cues):
            warnings.append("dubbing_not_rendered: translated speech requires human review; see dub_review.json")
        else:
            audio_plan = build_audio_plan(audio_stream_count, dubbing_enabled=True)
            audio_plan_path = write_audio_plan(audio_plan, destination / "audio_plan.json")
            warnings.extend(item for item in audio_plan.warnings if item not in warnings)
            report_progress(24, "voice_generation")
            voice_cache = destination / ".jamrig_voice_cache"
            voice_segments = synthesize_segments(dub_rows, dub_language, voice_cache)
            dubbed_work_path = destination / f".{source.stem}.jamrig_dubbed_work.mp4"
            render_source = render_dubbed_source(
                source, dubbed_work_path, voice_segments, info.duration_seconds,
                audio_plan=audio_plan.to_dict(),
            )
            shutil.rmtree(voice_cache, ignore_errors=True)
    censor_ranges = (
        find_censor_ranges(transcript_rows, censor_words)
        if censor_sound != "none" else []
    )
    if censor_ranges:
        report_progress(26, "audio_censor")
        censored_work_path = destination / f".{source.stem}.jamrig_censored_work.mp4"
        render_source = render_censored_source(
            render_source, censored_work_path, censor_ranges,
            info.duration_seconds, censor_sound,
        )
        warnings.append("audio_censor_review: detected words may be misrecognized; listen to the rendered audio")
    elif censor_sound != "none":
        warnings.append("audio_censor_no_matches: no configured words were detected in the transcript")
    report_progress(30, "silence_detect")
    silences = detect_silences(source)
    clean = destination / f"{source.stem}.clean.mp4"
    report_progress(38, "clean_render")
    render_without_silence(render_source, clean, info.duration_seconds, silences)
    platform_srt = srt if caption_render_allowed else None
    if srt and caption_rows and caption_render_allowed:
        retimed_srt = destination / f"{source.stem}.captions.clean.srt"
        platform_srt = write_kept_srt(
            caption_rows, _keep_ranges(info.duration_seconds, silences), retimed_srt
        )
    dims = {"1080p": (1920, 1080), "2k": (2560, 1440), "4k": (3840, 2160)}[resolution.lower()]
    vertical_dims = {"1080p": (1080, 1920), "2k": (1440, 2560), "4k": (2160, 3840)}[resolution.lower()]
    platform_dims = {"youtube": dims, "facebook": dims, "tiktok": vertical_dims, "instagram": vertical_dims}
    outputs = {}
    expected_dimensions: dict[str, tuple[int, int]] = {}
    for index, platform in enumerate(platforms):
        if platform not in platform_dims:
            warnings.append(f"Unknown platform skipped: {platform}")
            continue
        progress = 42 + int(33 * index / max(len(platforms), 1))
        report_progress(progress, f"platform:{platform}")
        target = destination / f"{source.stem}.{platform}.mp4"
        render_platform(clean, target, *platform_dims[platform], fps=info.fps or None, subtitle_path=platform_srt)
        outputs[platform] = str(target)
        expected_dimensions[platform] = platform_dims[platform]

    scene_analysis = None
    promo_plan: list[dict] = []
    if analyze_scenes:
        report_progress(78, "scene_analysis")
        try:
            vision = VisionAnalyzer(base_url=vision_base_url, model=vision_model)
            # Analyze the original timeline so scene, transcript, and Director timestamps stay aligned.
            scene_analysis, promo_plan = analyze_video_scenes(
                str(source), max(0.1, info.duration_seconds), destination / "understanding",
                vision=vision, count=shorts_count, transcript=transcript_rows,
            )
            if transcript_rows:
                (destination / "transcript_for_ranking.json").write_text(
                    json.dumps(transcript_rows, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            if any((scene.get("visual") or {}).get("source") == "fallback" for scene in scene_analysis or []):
                warnings.append("vision_fallback_used: no confirmed vision-model analysis for one or more scenes")
            if any(scene.get("model_unload_warning") for scene in scene_analysis or []):
                warnings.append("vision_model_unload_unconfirmed: check GPU memory before continuing")
        except (RuntimeError, OSError, ValueError) as exc:
            warnings.append(f"scene_analysis_failed:{exc}")
    evidence_graph = build_evidence_graph(
        getattr(info, "__dict__", {"path": str(source), "duration_seconds": info.duration_seconds}),
        transcript_rows, scene_analysis or [],
    )
    evidence_path = write_evidence_graph(evidence_graph, destination / "evidence.json")
    evidence_html = write_evidence_html(evidence_graph, destination / "Evidence_Lab.html")
    council_path = None
    if use_council:
        try:
            council = generate_council_report(
                evidence_graph, project_id=source.stem, model=council_model,
            )
            council_path = write_council_report(council, destination / "council_report.json")
        except (RuntimeError, OSError, ValueError) as exc:
            warnings.append(f"council_failed:{exc}; no council decision was applied")
    director_plan = None
    director_plan_path = None
    if use_director:
        report_progress(80, "director_plan")
        if transcript_rows or scene_analysis:
            try:
                silence_rows = [{"start": item.start, "end": item.end} for item in silences]
                language = _spoken_language(
                    transcript_rows, str(transcription_meta.get("language") or "unknown").lower()
                )
                director_plan = build_director_plan(
                    info.duration_seconds,
                    transcript_rows,
                    scene_analysis or [],
                    silence_rows,
                    model=director_model,
                    speech_language=language,
                    profile=profile,
                )
                attach_plan_evidence_refs(director_plan, evidence_graph)
                director_plan["model"] = director_model
                director_plan_path = destination / "director_plan.json"
                director_plan_path.write_text(
                    json.dumps(director_plan, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except (RuntimeError, OSError, ValueError) as exc:
                warnings.append(f"director_plan_failed:{exc}; heuristic promo plan retained without claiming four independent edits")
        else:
            warnings.append("director_plan_skipped:no transcript or scene analysis available")

    director_output_plans = director_plan.get("output_plans") if director_plan else None
    evidence_for_profile = " ".join(str(row.get("text", "")) for row in transcript_rows)
    evidence_for_profile += " " + " ".join(
        str((scene.get("visual") or {}).get("summary", ""))
        for scene in scene_analysis or [] if isinstance(scene.get("visual") or {}, dict)
    )
    content_profiles = director_plan.get("content_profiles", []) if director_plan else detect_profiles(evidence_for_profile)
    if profile and profile.casefold() not in {"auto", "general"}:
        content_profiles = [profile, *content_profiles]
    preserve_gameplay_frame = any("gaming" in str(name).casefold() for name in content_profiles)
    visual_category = profile if profile and profile.casefold() not in {"auto", "general"} else (
        content_profiles[0] if content_profiles else None
    )
    style_system = build_style_system(visual_style, style_config_data, category=visual_category)
    style_system.arabic_font, arabic_font_warning = resolve_font(style_system.arabic_font)
    style_system.latin_font, latin_font_warning = resolve_font(style_system.latin_font)
    style_system.validate()
    for font_warning in (arabic_font_warning, latin_font_warning):
        if font_warning and font_warning not in warnings:
            warnings.append(font_warning)
    if director_output_plans:
        for index, output_type in enumerate(OUTPUT_TYPES[:3], start=1):
            plan = director_output_plans[output_type]
            evidence_text = " ".join(str(row.get("text", "")) for row in transcript_rows)
            evidence_text += " " + " ".join(
                str((scene.get("visual") or {}).get("summary", ""))
                for scene in scene_analysis or [] if isinstance(scene.get("visual") or {}, dict)
            )
            evidence_folded = evidence_text.casefold()
            overlay_text = str(plan.get("overlay_text", "")).strip()
            if overlay_text and overlay_text.casefold() not in evidence_folded:
                plan["overlay_text"] = ""
                warnings.append(f"director_overlay_removed:{output_type}:not found in transcript or scene evidence")
            plan["keywords"] = [
                word for word in plan.get("keywords", [])
                if isinstance(word, str) and word.casefold() in evidence_folded
            ]
            report_progress(82 + int(12 * (index - 1) / 3), f"promo:{output_type}")
            captions_path = destination / f"{source.stem}.{output_type}.captions.srt"
            write_clip_srt(caption_rows, plan["start"], plan["end"], captions_path)
            overlay_path = destination / f"{source.stem}.{output_type}.overlay.srt"
            write_overlay_srt(plan.get("overlay_text", ""), plan["end"] - plan["start"], overlay_path)
            rendered_captions = bool(caption_rows and caption_render_allowed)
            rendered_overlay = bool(overlay_path.read_text(encoding="utf-8").strip())
            refs = plan.get("evidence_refs", [])
            if not isinstance(refs, list):
                refs = []
            effect = make_effect_decision(visual_effect, evidence_refs=refs)
            timeline = Timeline.for_single_source_clip(
                project_id=source.stem, source_id=str(source), source_duration=info.duration_seconds,
                start=plan["start"], end=plan["end"], evidence_refs=refs,
                include_captions=rendered_captions, include_overlay=rendered_overlay,
                preserve_full_frame=preserve_gameplay_frame,
                effect_decisions=[effect.to_dict()],
            )
            timeline_path = timeline.write(destination / f"{source.stem}.{output_type}.timeline.json")
            target = destination / f"{source.stem}.{output_type}.mp4"
            render_promo(
                render_source, target, plan["start"], plan["end"],
                captions_path=captions_path if rendered_captions else None,
                overlay_path=overlay_path if rendered_overlay else None,
                logo_path=logo_path,
                jingle_path=jingle_path,
                preserve_full_frame=preserve_gameplay_frame,
                timeline=timeline,
                style_system=style_system,
            )
            outputs[output_type] = str(target)
            expected_dimensions[output_type] = (1080, 1920)
            plan["path"] = str(target)
            plan["captions_path"] = str(captions_path) if rendered_captions else None
            plan["timeline_path"] = str(timeline_path)
            plan["visual_style"] = style_system.style_id
            plan["captions_review_required"] = bool(caption_blockers)
            plan["branding"] = {"logo_enabled": bool(logo_path), "jingle_enabled": bool(jingle_path)}
            # Keep the older promo_01 alias for existing automation; it references the first real edit.
            if index == 1:
                alias = destination / f"{source.stem}.promo_01.mp4"
                if alias != target:
                    shutil.copy2(target, alias)
                outputs["promo_01"] = str(alias)
                expected_dimensions["promo_01"] = (1080, 1920)

    elif promo_plan:
        # Legacy scene-only previews remain available, but are not mislabeled as the four independent outputs.
        for index, promo in enumerate(promo_plan, start=1):
            report_progress(82 + int(12 * (index - 1) / max(len(promo_plan), 1)), f"promo:{index}")
            target = destination / f"{source.stem}.promo_{index:02d}.mp4"
            effect = make_effect_decision(visual_effect)
            timeline = Timeline.for_single_source_clip(
                project_id=source.stem, source_id=str(source), source_duration=info.duration_seconds,
                start=promo["start"], end=promo["end"],
                preserve_full_frame=preserve_gameplay_frame,
                effect_decisions=[effect.to_dict()],
            )
            timeline_path = timeline.write(destination / f"{source.stem}.promo_{index:02d}.timeline.json")
            render_promo(
                render_source, target, promo["start"], promo["end"],
                logo_path=logo_path, jingle_path=jingle_path,
                preserve_full_frame=preserve_gameplay_frame,
                timeline=timeline,
                style_system=style_system,
            )
            outputs[f"promo_{index:02d}"] = str(target)
            expected_dimensions[f"promo_{index:02d}"] = (1080, 1920)
            promo["timeline_path"] = str(timeline_path)

    full_original = destination / f"{source.stem}.full_original{source.suffix or '.mp4'}"
    _copy_full_original(source, full_original)
    outputs["full_original"] = str(full_original)
    expected_dimensions["full_original"] = (info.width, info.height)
    transcript_language = _spoken_language(
        transcript_rows, str(transcription_meta.get("language") or spoken_language or "unknown").lower()
    )
    output_plan = plan_four_outputs(
        transcript_rows, scene_analysis or [], promo_plan, transcript_language,
        profile=profile,
        director_plans=director_output_plans,
        full_original_path=str(full_original),
    )
    attach_plan_evidence_refs(output_plan, evidence_graph)
    for output_type in OUTPUT_TYPES[:3]:
        if output_type in outputs and output_type in output_plan["outputs"]:
            output_plan["outputs"][output_type]["path"] = outputs[output_type]
            output_plan["outputs"][output_type]["status"] = "rendered"
    if profile:
        output_plan["selected_profile"] = profile
    output_plan["outputs"]["full_original"]["status"] = "rendered"
    output_plan["outputs"]["full_original"]["end"] = info.duration_seconds
    output_plan["branding"] = {
        "logo_enabled": bool(logo_path),
        "logo_path": logo_path,
        "jingle_enabled": bool(jingle_path),
        "jingle_path": jingle_path,
        "applied_to": [name for name in OUTPUT_TYPES[:3] if name in outputs],
    }
    output_plan_path = destination / "four_output_plan.json"
    output_plan_path.write_text(json.dumps(output_plan, ensure_ascii=False, indent=2), encoding="utf-8")
    seo_proposals = generate_seo_proposals(
        evidence_graph.transcript_segments, evidence_graph.scenes,
    )
    seo_plan_path = destination / "seo_plan.json"
    seo_plan_path.write_text(json.dumps(seo_proposals.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    cover_plan_path = destination / "cover_plan.json"
    cover_plan: dict = {
        "schema_version": 1,
        "selected_cover": None,
        "requires_user_approval": True,
        "candidates": [],
        "renderer_limitations": [
            "Drafts use source frames and evidence-quoted text only.",
            "This renderer does not remove backgrounds or detect/track subjects.",
            "A human must select and approve a cover before publication.",
        ],
    }
    try:
        cover_candidates = generate_cover_candidates(
            evidence_graph, count=3, font_ar=style_system.arabic_font,
        )
        for candidate in cover_candidates:
            candidate.palette.update({
                "background": style_system.palette["background"],
                "text": style_system.caption_color,
                "accent": style_system.palette["accent"],
            })
            draft_path = render_cover_draft(
                candidate, output_dir=destination / "covers", video_path=source,
                width=1280, height=720,
            )
            cover_plan["candidates"].append({
                **candidate.to_dict(),
                "weighted_score": score_cover_candidate(candidate),
                "draft_path": str(draft_path.relative_to(destination)),
                "draft_status": "rendered_unapproved",
            })
        if not cover_candidates:
            warnings.append("cover_drafts_skipped:no transcript or scene evidence available")
    except (RuntimeError, OSError, ValueError) as exc:
        warnings.append(f"cover_draft_failed:{exc}; no cover was approved or selected")
    cover_plan_path.write_text(json.dumps(cover_plan, ensure_ascii=False, indent=2), encoding="utf-8")
    quality = check_outputs(outputs, expected_dimensions)
    if not quality["ok"]:
        warnings.append("quality_gate_failed: one or more output files did not pass media validation")
    package_platforms = [platform for platform in platforms if platform in outputs]
    publish_packages = build_platform_packages(
        destination, package_platforms, outputs,
        seo_plan_path=seo_plan_path, cover_plan_path=cover_plan_path,
        captions_path=platform_srt, quality_ok=bool(quality["ok"]),
    )
    library = load_library(destination / "editorial_library.json")
    evidence_text = " ".join(str(row.get("text", "")) for row in transcript_rows)
    if scene_analysis:
        evidence_text += " " + " ".join(str((row.get("visual") or {}).get("summary", "")) for row in scene_analysis)
    brain = build_brain_report(
        source_metadata=getattr(info, "__dict__", {"path": str(source), "duration_seconds": info.duration_seconds}),
        scenes=scene_analysis or [],
        transcript=transcript_rows,
        outputs=outputs,
        quality=quality,
        warnings=warnings,
        library_version=int(library.get("version", 1)),
        creative_plan=output_plan,
        evidence_summary={
            "status": "ready",
            "graph_path": str(evidence_path),
            "html_path": str(evidence_html),
            "transcript_hash": evidence_graph.transcript_hash,
            "scene_hash": evidence_graph.scene_hash,
            "graph_hash": evidence_graph.graph_hash,
            "transcript_references": len(evidence_graph.transcript_segments),
            "scene_references": len(evidence_graph.scenes),
            "summary": f"{len(evidence_graph.transcript_segments)} transcript segments and {len(evidence_graph.scenes)} scenes; evidence links are temporal references, not approvals.",
        },
    )
    brain["content_category"] = infer_categories(evidence_text, library)
    brain_json, brain_html = write_brain_report(brain, destination)
    memory = ProjectMemory(destination / "jamrig_memory.sqlite3")
    project_key = source.stem
    memory.upsert_project(project_key, str(source), "completed", str(brain_json), {"resolution": resolution, "outputs": outputs})
    memory.record_event(project_key, "production", "completed", "Quality Gate passed" if quality["ok"] else "Quality Gate reported warnings")
    if dubbed_work_path and dubbed_work_path.exists():
        dubbed_work_path.unlink()
    if censored_work_path and censored_work_path.exists():
        censored_work_path.unlink()
    report_progress(96, "write_report")
    report = {
        "status": "completed",
        "input": str(source),
        "manifest": str(manifest),
        "clean_video": str(clean),
        "silence_count": len(silences),
        "silences": [{"start": s.start, "end": s.end} for s in silences],
        "transcript": str(transcript) if transcript else None,
        "captions": str(srt) if srt else None,
        "spoken_language": transcript_language,
        "caption_language": caption_language,
        "dub_language": dub_language,
        "audio_censor": {
            "sound": censor_sound,
            "censored_spans": len(censor_ranges),
            "ranges": [[round(start, 3), round(end, 3)] for start, end in censor_ranges],
        },
        "scene_count": len(scene_analysis or []),
        "promo_plan": promo_plan,
        "four_output_plan": str(output_plan_path),
        "seo_plan": str(seo_plan_path),
        "cover_plan": str(cover_plan_path),
        "publish_packages": publish_packages,
        "director_plan": str(director_plan_path) if director_plan_path else None,
        "director_render_decisions_applied": bool(director_output_plans),
        "director_longform_render_decisions_applied": False,
        "outputs": outputs,
        "branding": output_plan["branding"],
        "visual_style": style_system.style_id,
        "visual_effect": visual_effect,
        "quality": quality,
        "brain_report": str(brain_json),
        "brain_report_html": str(brain_html),
        "editorial_library": str(destination / "editorial_library.json"),
        "project_memory": str(destination / "jamrig_memory.sqlite3"),
        "warnings": warnings,
        "evidence_graph": str(evidence_path),
        "evidence_lab": str(evidence_html),
        "council_report": str(council_path) if council_path else None,
        "audio_plan": str(audio_plan_path),
        "caption_review": str(caption_review_path),
        "dub_review": str(dub_review_path) if dub_review_path else None,
    }
    (destination / "processing_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report_progress(100, "complete")
    return report
