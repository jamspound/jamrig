from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any

EFFECT_REGISTRY = {"none", "fade", "soft_grade"}
RENDERABLE_EFFECTS = {"fade", "soft_grade"}


@dataclass
class EffectDecision:
    effect_id: str
    action: str = "apply"
    intensity: float = 0.5
    target_track_id: str = "video"
    evidence_refs: list[str] = field(default_factory=list)
    provenance: str = "user"
    fallback: str = "none"
    reason: str = ""

    def validate(self) -> "EffectDecision":
        if not isinstance(self.action, str) or self.action not in {"apply", "skip"}:
            raise ValueError("Effect action must be apply or skip")
        if not isinstance(self.effect_id, str) or self.effect_id not in EFFECT_REGISTRY:
            raise ValueError(f"Unknown effect_id: {self.effect_id}")
        if not isinstance(self.fallback, str) or self.fallback not in {"none", "fade"}:
            raise ValueError("Effect fallback must be none or fade")
        if not isinstance(self.target_track_id, str) or not self.target_track_id.strip():
            raise ValueError("Effect decisions need a target track id")
        if not isinstance(self.provenance, str) or not self.provenance.strip():
            raise ValueError("Effect decisions require provenance")
        if not isinstance(self.evidence_refs, list) or not all(
            isinstance(ref, str) and ref.strip() for ref in self.evidence_refs
        ):
            raise ValueError("evidence_refs must contain non-empty strings")
        if (isinstance(self.intensity, bool) or not isinstance(self.intensity, (int, float))
                or not math.isfinite(float(self.intensity)) or not 0 <= float(self.intensity) <= 1):
            raise ValueError("Effect intensity must be between 0 and 1")
        if self.action == "apply":
            if self.effect_id == "none":
                raise ValueError("An active effect cannot use effect_id 'none'")
            if self.effect_id not in RENDERABLE_EFFECTS:
                raise ValueError(f"Effect is not supported by this renderer: {self.effect_id}")
        elif not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("Skipped effects must include a reason")
        if self.effect_id == "none" and self.fallback != "none":
            raise ValueError("Disabled effects may not activate a fallback")
        return self

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)


def make_effect_decision(effect_id: str = "none", *, evidence_refs: list[str] | None = None) -> EffectDecision:
    if effect_id == "none":
        return EffectDecision(
            effect_id="none", action="skip", target_track_id="video", fallback="none",
            reason="Effect disabled by user", provenance="user",
        ).validate()
    return EffectDecision(
        effect_id=effect_id, action="apply", target_track_id="video",
        evidence_refs=list(evidence_refs or []), provenance="user-selected effect",
        intensity=0.5, fallback="none",
    ).validate()


def validate_effect_decisions(decisions: list[EffectDecision | dict[str, Any]], track_kinds: dict[str, str]) -> list[EffectDecision]:
    validated: list[EffectDecision] = []
    for item in decisions:
        decision = item if isinstance(item, EffectDecision) else EffectDecision(**item)
        decision.validate()
        if decision.action == "apply" and track_kinds.get(decision.target_track_id) != "video":
            raise ValueError("Renderer cannot apply a visual effect to a non-video track")
        validated.append(decision)
    return validated


def ffmpeg_video_filters(decisions: list[EffectDecision | dict[str, Any]], duration: float) -> list[str]:
    """Build filters only from the renderer-owned allowlist; never accept raw FFmpeg text."""
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Effect duration must be positive")
    parsed = validate_effect_decisions(decisions, {"video": "video"})
    filters: list[str] = []
    for decision in parsed:
        if decision.action != "apply":
            continue
        if decision.effect_id == "fade":
            fade_seconds = min(0.25, duration / 3)
            if fade_seconds > 0:
                filters.extend([f"fade=t=in:st=0:d={fade_seconds:.3f}",
                                f"fade=t=out:st={max(0.0, duration - fade_seconds):.3f}:d={fade_seconds:.3f}"])
        elif decision.effect_id == "soft_grade":
            amount = float(decision.intensity)
            contrast = 1.0 + 0.06 * amount
            saturation = 1.0 + 0.08 * amount
            filters.append(f"eq=contrast={contrast:.3f}:saturation={saturation:.3f}")
        else:  # Defensive: validation above should make this unreachable.
            if decision.fallback == "fade":
                fade_seconds = min(0.25, duration / 3)
                filters.extend([f"fade=t=in:st=0:d={fade_seconds:.3f}",
                                f"fade=t=out:st={max(0.0, duration - fade_seconds):.3f}:d={fade_seconds:.3f}"])
            else:
                raise ValueError(f"Unsupported renderer effect: {decision.effect_id}")
    return filters
