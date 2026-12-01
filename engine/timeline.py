from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any

TRACK_KINDS = {"video", "caption", "voice", "game_audio", "music", "sfx", "overlay"}


def _finite_number(name: str, value: Any, *, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return number


@dataclass
class TimelineClip:
    clip_id: str
    source_id: str
    source_start: float
    source_end: float
    timeline_start: float
    timeline_end: float
    crop: dict[str, Any] = field(default_factory=lambda: {"mode": "fill"})
    speed: float = 1.0
    transitions_in: list[dict[str, Any]] = field(default_factory=list)
    transitions_out: list[dict[str, Any]] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)

    def validate(self) -> "TimelineClip":
        if not self.clip_id.strip() or not self.source_id.strip():
            raise ValueError("Timeline clips need non-empty clip_id and source_id")
        source_start = _finite_number("source_start", self.source_start, minimum=0)
        source_end = _finite_number("source_end", self.source_end, minimum=0)
        timeline_start = _finite_number("timeline_start", self.timeline_start, minimum=0)
        timeline_end = _finite_number("timeline_end", self.timeline_end, minimum=0)
        speed = _finite_number("speed", self.speed, minimum=0.25)
        if speed > 4.0:
            raise ValueError("speed must not exceed 4.0")
        if source_end <= source_start or timeline_end <= timeline_start:
            raise ValueError("Timeline clip ranges must have positive duration")
        expected = (source_end - source_start) / speed
        if abs((timeline_end - timeline_start) - expected) > 0.025:
            raise ValueError("Timeline duration must equal source duration divided by speed")
        if not isinstance(self.crop, dict):
            raise ValueError("crop must be an object")
        if not all(isinstance(ref, str) and ref.strip() for ref in self.evidence_refs):
            raise ValueError("evidence_refs must contain non-empty strings")
        if not isinstance(self.transitions_in, list) or not isinstance(self.transitions_out, list):
            raise ValueError("transitions must be lists")
        for transition in [*self.transitions_in, *self.transitions_out]:
            if not isinstance(transition, dict):
                raise ValueError("transition entries must be objects")
        return self

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "TimelineClip":
        clip = cls(**value)
        return clip.validate()


@dataclass
class TimelineTrack:
    track_id: str
    kind: str
    clips: list[TimelineClip]
    volume: float = 1.0
    enabled: bool = True

    def validate(self, source_duration: float, timeline_duration: float) -> "TimelineTrack":
        if not self.track_id.strip() or self.kind not in TRACK_KINDS:
            raise ValueError(f"Invalid timeline track: {self.track_id!r} / {self.kind!r}")
        volume = _finite_number("track volume", self.volume, minimum=0)
        if volume > 2.0:
            raise ValueError("track volume must not exceed 2.0")
        if not isinstance(self.enabled, bool) or not isinstance(self.clips, list):
            raise ValueError("track enabled must be boolean and clips must be a list")
        ordered = sorted(self.clips, key=lambda clip: clip.timeline_start)
        for clip in ordered:
            source_end = _finite_number("source_end", clip.source_end, minimum=0)
            if source_end > source_duration + 0.025:
                raise ValueError(f"Clip {clip.clip_id} exceeds source duration")
            clip.validate()
            if clip.timeline_end > timeline_duration + 0.025:
                raise ValueError(f"Clip {clip.clip_id} exceeds timeline duration")
        if self.kind == "video":
            for previous, current in zip(ordered, ordered[1:]):
                if current.timeline_start < previous.timeline_end - 0.025:
                    raise ValueError("Video clips on a single track may not overlap")
        return self

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "TimelineTrack":
        data = dict(value)
        data["clips"] = [TimelineClip.from_dict(item) for item in data.get("clips", [])]
        track = cls(**data)
        return track


@dataclass
class Timeline:
    project_id: str
    source_duration: float
    tracks: list[TimelineTrack]
    effect_decisions: list[dict[str, Any]] = field(default_factory=list)
    schema_version: int = 1

    @property
    def duration(self) -> float:
        return max((clip.timeline_end for track in self.tracks for clip in track.clips), default=0.0)

    def validate(self) -> "Timeline":
        if not self.project_id.strip():
            raise ValueError("project_id must not be empty")
        if self.schema_version != 1:
            raise ValueError("Unsupported Timeline schema_version")
        source_duration = _finite_number("source_duration", self.source_duration, minimum=0)
        if source_duration <= 0:
            raise ValueError("source_duration must be positive")
        if not isinstance(self.tracks, list) or not self.tracks:
            raise ValueError("Timeline must contain at least one track")
        track_ids = [track.track_id for track in self.tracks]
        if len(track_ids) != len(set(track_ids)):
            raise ValueError("Timeline track_id values must be unique")
        all_clips = [clip for track in self.tracks for clip in track.clips]
        clip_ids = [clip.clip_id for clip in all_clips]
        if len(clip_ids) != len(set(clip_ids)):
            raise ValueError("Timeline clip_id values must be unique")
        duration = max((clip.timeline_end for clip in all_clips), default=0.0)
        if duration <= 0:
            raise ValueError("Timeline must contain a clip with positive duration")
        for track in self.tracks:
            track.validate(source_duration, duration)
        if not isinstance(self.effect_decisions, list) or not all(
            isinstance(item, dict) for item in self.effect_decisions
        ):
            raise ValueError("effect_decisions must be a list of objects")
        return self

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Timeline":
        data = dict(value)
        data["tracks"] = [TimelineTrack.from_dict(item) for item in data.get("tracks", [])]
        timeline = cls(**data)
        return timeline.validate()

    def write(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    @classmethod
    def for_single_source_clip(
        cls,
        *,
        project_id: str,
        source_id: str,
        source_duration: float,
        start: float,
        end: float,
        evidence_refs: list[str] | None = None,
        include_captions: bool = False,
        include_overlay: bool = False,
        overlay_duration: float | None = None,
        preserve_full_frame: bool = False,
        effect_decisions: list[dict[str, Any]] | None = None,
    ) -> "Timeline":
        start = _finite_number("start", start, minimum=0)
        end = _finite_number("end", end, minimum=0)
        if end <= start or end > source_duration + 0.025:
            raise ValueError("Output source range must be positive and within source duration")
        duration = round(end - start, 3)
        video = TimelineClip(
            clip_id="video-1", source_id=source_id, source_start=start, source_end=end,
            timeline_start=0.0, timeline_end=duration,
            crop={"mode": "fit_blur" if preserve_full_frame else "fill"},
            evidence_refs=list(evidence_refs or []),
        )
        tracks = [TimelineTrack(track_id="video", kind="video", clips=[video])]
        if include_captions:
            tracks.append(TimelineTrack(
                track_id="captions", kind="caption", clips=[TimelineClip(
                    clip_id="captions-1", source_id=source_id, source_start=start, source_end=end,
                    timeline_start=0.0, timeline_end=duration, evidence_refs=list(evidence_refs or []),
                )],
            ))
        if include_overlay:
            card_duration = min(duration, 3.0) if overlay_duration is None else _finite_number(
                "overlay_duration", overlay_duration, minimum=0
            )
            card_duration = round(min(card_duration, duration, 3.0), 3)
            if card_duration <= 0:
                raise ValueError("Overlay duration must be positive")
            tracks.append(TimelineTrack(
                track_id="overlay", kind="overlay", clips=[TimelineClip(
                    clip_id="overlay-1", source_id=source_id, source_start=start,
                    source_end=start + card_duration, timeline_start=0.0,
                    timeline_end=card_duration, evidence_refs=list(evidence_refs or []),
                )],
            ))
        return cls(
            project_id=project_id, source_duration=source_duration, tracks=tracks,
            effect_decisions=list(effect_decisions or []),
        ).validate()


@dataclass
class EditCommand:
    command_id: str
    type: str
    target_clip_id: str
    before: dict[str, Any]
    after: dict[str, Any]
    author: str
    timestamp: str
    reason: str

    @classmethod
    def replace_clip(
        cls, timeline: Timeline, clip_id: str, replacement: TimelineClip,
        *, author: str = "user", reason: str = "manual edit",
    ) -> tuple[Timeline, "EditCommand"]:
        timeline.validate()
        replacement.validate()
        found = None
        for track in timeline.tracks:
            for index, clip in enumerate(track.clips):
                if clip.clip_id == clip_id:
                    found = (track, index, clip)
                    break
            if found:
                break
        if not found:
            raise KeyError(f"Unknown clip_id: {clip_id}")
        track, index, before_clip = found
        if replacement.clip_id != clip_id:
            raise ValueError("Replacement must preserve the target clip_id")
        updated_tracks = [replace(item, clips=list(item.clips)) for item in timeline.tracks]
        target_track = next(item for item in updated_tracks if item.track_id == track.track_id)
        target_track.clips[index] = replacement
        updated = replace(timeline, tracks=updated_tracks).validate()
        command = cls(
            command_id=f"replace-{clip_id}-{int(datetime.now(timezone.utc).timestamp() * 1000)}",
            type="replace_clip", target_clip_id=clip_id,
            before=asdict(before_clip), after=asdict(replacement), author=author,
            timestamp=datetime.now(timezone.utc).isoformat(), reason=reason,
        )
        return updated, command

    def apply(self, timeline: Timeline) -> Timeline:
        if self.type != "replace_clip":
            raise ValueError("Unsupported edit command type")
        current = _find_clip(timeline, self.target_clip_id)
        if asdict(current) != self.before:
            raise ValueError("EditCommand before-state does not match current Timeline")
        replacement = TimelineClip.from_dict(self.after)
        updated = _replace_clip_in_timeline(timeline, self.target_clip_id, replacement)
        return updated.validate()

    def reverse(self, timeline: Timeline) -> Timeline:
        if self.type != "replace_clip":
            raise ValueError("Unsupported edit command type")
        current = _find_clip(timeline, self.target_clip_id)
        if asdict(current) != self.after:
            raise ValueError("Cannot reverse: current clip does not match command after-state")
        original = TimelineClip.from_dict(self.before)
        return _replace_clip_in_timeline(timeline, self.target_clip_id, original).validate()


def _find_clip(timeline: Timeline, clip_id: str) -> TimelineClip:
    for track in timeline.tracks:
        for clip in track.clips:
            if clip.clip_id == clip_id:
                return clip
    raise KeyError(f"Unknown clip_id: {clip_id}")


def _replace_clip_in_timeline(timeline: Timeline, clip_id: str, replacement: TimelineClip) -> Timeline:
    updated_tracks = [replace(track, clips=list(track.clips)) for track in timeline.tracks]
    for track in updated_tracks:
        for index, clip in enumerate(track.clips):
            if clip.clip_id == clip_id:
                track.clips[index] = replacement
                return replace(timeline, tracks=updated_tracks)
    raise KeyError(f"Unknown clip_id: {clip_id}")
