from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
import re
from typing import Any

from engine.effects import EffectDecision, ffmpeg_video_filters, make_effect_decision, validate_effect_decisions
from engine.styles import StyleSystem, build_style_system
from engine.timeline import Timeline


def _escape_filter_path(path: str | Path) -> str:
    return str(Path(path).resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _subtitle_filter(path: str | Path, style: str) -> str:
    return f"subtitles='{_escape_filter_path(path)}':force_style='{style}'"


def _as_timeline(value: Timeline | dict[str, Any] | None) -> Timeline | None:
    if value is None:
        return None
    if isinstance(value, Timeline):
        return value.validate()
    if isinstance(value, dict):
        return Timeline.from_dict(value)
    raise TypeError("timeline must be a Timeline or serialized Timeline object")


def _srt_end_seconds(path: str | Path) -> float:
    text = Path(path).read_text(encoding="utf-8-sig")
    times = re.findall(r"(?m)(\d{2}):(\d{2}):(\d{2}),(\d{3})\s+-->\s+(\d{2}):(\d{2}):(\d{2}),(\d{3})", text)
    ends = [int(h2) * 3600 + int(m2) * 60 + int(s2) + int(ms2) / 1000
            for _, _, _, _, h2, m2, s2, ms2 in times]
    return max(ends, default=0.0)


def _validate_render_timeline(
    timeline: Timeline,
    start: float,
    end: float,
    captions_path: str | Path | None,
    overlay_path: str | Path | None,
) -> tuple[bool, list[EffectDecision]]:
    video_tracks = [track for track in timeline.tracks if track.enabled and track.kind == "video"]
    if len(video_tracks) != 1 or len(video_tracks[0].clips) != 1:
        raise ValueError("This renderer supports exactly one enabled video track with one source clip")
    video_track = video_tracks[0]
    clip = video_track.clips[0]
    if abs(clip.source_start - start) > 0.025 or abs(clip.source_end - end) > 0.025:
        raise ValueError("Timeline source range does not match requested render range")
    if abs(clip.timeline_start) > 0.025 or abs(clip.timeline_end - (end - start)) > 0.025:
        raise ValueError("This renderer requires a single clip starting at timeline zero")
    crop_mode = clip.crop.get("mode", "fill")
    if set(clip.crop) - {"mode"}:
        raise ValueError("This renderer does not implement Timeline crop parameters")
    if crop_mode not in {"fill", "fit_blur"}:
        raise ValueError(f"This renderer does not support Timeline crop mode: {crop_mode}")
    for track in timeline.tracks:
        if not track.enabled:
            continue
        if track.kind not in {"video", "caption", "overlay"}:
            raise ValueError(f"This short renderer does not implement enabled {track.kind!r} tracks")
        if any(item.speed != 1.0 for item in track.clips):
            raise ValueError("This renderer does not support non-1x Timeline speed")
        if track.kind != "video" and any(clip.transitions_in or clip.transitions_out for clip in track.clips):
            raise ValueError("Renderer cannot apply transitions to non-video Timeline tracks")
        if track.kind == "video" and any(clip.transitions_in or clip.transitions_out for clip in track.clips):
            raise ValueError("This renderer does not implement Timeline transitions")
    has_caption_track = any(track.enabled and track.kind == "caption" for track in timeline.tracks)
    has_overlay_track = any(track.enabled and track.kind == "overlay" for track in timeline.tracks)
    if has_caption_track != bool(captions_path):
        raise ValueError("Caption sidecar presence does not match enabled caption Timeline track")
    if has_overlay_track != bool(overlay_path):
        raise ValueError("Overlay sidecar presence does not match enabled overlay Timeline track")
    if captions_path:
        caption_track = next(track for track in timeline.tracks if track.enabled and track.kind == "caption")
        if len(caption_track.clips) != 1 or abs(caption_track.clips[0].timeline_end - (end - start)) > 0.025:
            raise ValueError("Caption Timeline duration must match the rendered clip")
        if _srt_end_seconds(captions_path) > (end - start) + 0.025:
            raise ValueError("Caption SRT extends beyond the rendered Timeline duration")
    if overlay_path:
        overlay_track = next(track for track in timeline.tracks if track.enabled and track.kind == "overlay")
        if len(overlay_track.clips) != 1:
            raise ValueError("This renderer supports one overlay clip per sidecar")
        sidecar_end = _srt_end_seconds(overlay_path)
        overlay_end = overlay_track.clips[0].timeline_end
        if sidecar_end <= 0 or sidecar_end > min(end - start, 3.0) + 0.001:
            raise ValueError("Overlay SRT duration must be positive, at most three seconds, and within the clip")
        if abs(overlay_end - sidecar_end) > 0.001:
            raise ValueError("Overlay Timeline duration does not match its SRT sidecar")
    track_kinds = {track.track_id: track.kind for track in timeline.tracks}
    decisions = validate_effect_decisions(timeline.effect_decisions, track_kinds)
    if any(decision.action == "apply" and decision.target_track_id != video_track.track_id for decision in decisions):
        raise ValueError("Visual effects must target the rendered video track")
    return crop_mode == "fit_blur", decisions


def _logo_xy(position: str, margin: int) -> tuple[str, str]:
    positions = {
        "top_left": (str(margin), str(margin)),
        "top_right": (f"W-w-{margin}", str(margin)),
        "bottom_left": (str(margin), f"H-h-{margin}"),
        "bottom_right": (f"W-w-{margin}", f"H-h-{margin}"),
    }
    if position not in positions:
        raise ValueError(f"Unsupported logo position: {position}")
    return positions[position]


def _effect_chain(filters: list[str], input_label: str, output_label: str, graph: list[str]) -> None:
    if not filters:
        graph.append(f"[{input_label}]null,format=yuv420p[{output_label}]")
    else:
        graph.append(f"[{input_label}]{','.join(filters + ['format=yuv420p'])}[{output_label}]")


def render_promo(
    input_path: str | Path,
    output_path: str | Path,
    start: float,
    end: float,
    width: int = 1080,
    height: int = 1920,
    *,
    captions_path: str | Path | None = None,
    overlay_path: str | Path | None = None,
    logo_path: str | Path | None = None,
    jingle_path: str | Path | None = None,
    preserve_full_frame: bool = False,
    timeline: Timeline | dict[str, Any] | None = None,
    style_system: StyleSystem | dict[str, Any] | None = None,
    effect_decisions: list[EffectDecision | dict[str, Any]] | None = None,
) -> Path:
    """Render one deterministic short edit; Full Original never enters this function."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg was not found on PATH")
    if end <= start:
        raise ValueError("Promo end must be after start")
    for label, path in (("logo", logo_path), ("jingle", jingle_path)):
        if path and not Path(path).is_file():
            raise FileNotFoundError(f"Configured {label} file does not exist: {path}")
    style = (
        style_system.validate() if isinstance(style_system, StyleSystem)
        else StyleSystem(**style_system).validate() if isinstance(style_system, dict)
        else build_style_system()
    )
    current_timeline = _as_timeline(timeline)
    if current_timeline is not None:
        preserve_full_frame, decisions = _validate_render_timeline(
            current_timeline, start, end, captions_path, overlay_path
        )
        if effect_decisions is not None:
            external = [item.to_dict() if isinstance(item, EffectDecision) else item for item in effect_decisions]
            if external != current_timeline.effect_decisions:
                raise ValueError("External effect decisions must match the serialized Timeline")
    else:
        decisions = validate_effect_decisions(effect_decisions or [make_effect_decision("none")], {"video": "video"})
    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    duration = end - start
    graph: list[str] = []
    if preserve_full_frame:
        graph.extend([
            "[0:v]split=2[bg][fg]",
            f"[bg]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},boxblur=22:2[blurred]",
            f"[fg]scale={width}:{height}:force_original_aspect_ratio=decrease[fit]",
            "[blurred][fit]overlay=(W-w)/2:(H-h)/2[framed]",
        ])
        base_label = "framed"
        video_filters: list[str] = []
    else:
        base_label = "base"
        video_filters = [
            f"scale={width}:{height}:force_original_aspect_ratio=increase",
            f"crop={width}:{height}:(iw-{width})/2:(ih-{height})/2",
        ]
    if captions_path:
        if not Path(captions_path).is_file():
            raise FileNotFoundError(f"Configured captions file does not exist: {captions_path}")
        video_filters.append(_subtitle_filter(captions_path, style.subtitle_force_style(width, height)))
    if overlay_path:
        if not Path(overlay_path).is_file():
            raise FileNotFoundError(f"Configured overlay file does not exist: {overlay_path}")
        video_filters.append(_subtitle_filter(overlay_path, style.subtitle_force_style(width, height, overlay=True)))
    video_filters.append("format=yuv420p")
    graph.append(f"[{base_label}]{','.join(video_filters)}[vbase]" if preserve_full_frame else
                 f"[0:v]{','.join(video_filters)}[vbase]")

    command = ["-y", "-hide_banner", "-ss", f"{start:.3f}", "-i", str(input_path)]
    logo_index = None
    jingle_index = None
    next_index = 1
    if logo_path:
        command += ["-loop", "1", "-i", str(Path(logo_path).resolve())]
        logo_index = next_index
        next_index += 1
    if jingle_path:
        command += ["-i", str(Path(jingle_path).resolve())]
        jingle_index = next_index
    if logo_index is not None:
        logo_policy = style.logo_policy
        logo_width = max(64, min(int(width * float(logo_policy.get("scale", 0.16))), int(width * 0.35)))
        graph.append(
            f"[{logo_index}:v]scale={logo_width}:-1:flags=lanczos,"
            f"colorchannelmixer=aa={float(logo_policy.get('opacity', 0.85)):.3f}[logo]"
        )
        x, y = _logo_xy(str(logo_policy.get("position", "top_right")), int(logo_policy.get("margin", 48)))
        graph.append(f"[vbase][logo]overlay=x={x}:y={y}:shortest=1[vpre_fx]")
    else:
        graph.append("[vbase]null[vpre_fx]")
    _effect_chain(ffmpeg_video_filters(decisions, duration), "vpre_fx", "vout", graph)
    if jingle_index is not None:
        graph.append(
            f"[{jingle_index}:a]atrim=start=0:duration=0.9,asetpts=PTS-STARTPTS,"
            "volume=0.18,afade=t=out:st=0.55:d=0.35[jingle]"
        )
        graph.append("[0:a][jingle]amix=inputs=2:duration=first:dropout_transition=0[aout]")
        audio_map = ["-map", "[aout]"]
    else:
        audio_map = ["-map", "0:a?"]
    command = [ffmpeg, *command]
    command += [
        "-t", f"{duration:.3f}", "-filter_complex", ";".join(graph),
        "-map", "[vout]", *audio_map,
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:])
    return output
