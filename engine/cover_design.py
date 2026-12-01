from __future__ import annotations

import math
import re
import shutil
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping


SCORE_WEIGHTS = {
    "readability": 0.35,
    "truthfulness": 0.30,
    "subject_clarity": 0.20,
    "brand_fit": 0.10,
    "curiosity": 0.05,
}
LAYOUTS = {"left_text", "right_text", "center_stack", "bottom_band"}
DEFAULT_PALETTE = {"background": "#111827", "text": "#FFFFFF", "accent": "#67E8F9"}
_MAX_TEXT = 160
_MAX_DIMENSION = 4096


@dataclass
class CoverCandidate:
    """A reviewable cover concept; source wording is traceable, never implicitly approved."""

    cover_id: str
    frame_time: float
    headline: str
    supporting_text: str
    layout: str
    palette: dict[str, str]
    font_ar: str
    readability_score: float
    curiosity_score: float
    truthfulness_score: float
    evidence_refs: list[str]
    subject_clarity_score: float = 0.5
    brand_fit_score: float = 0.5
    text_evidence_refs: dict[str, list[str]] = field(default_factory=dict)
    user_approved: bool = False

    def validate(self) -> "CoverCandidate":
        if not isinstance(self.cover_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", self.cover_id):
            raise ValueError("cover_id must be 1-64 safe ASCII letters, digits, underscores, or hyphens")
        if isinstance(self.frame_time, bool) or not isinstance(self.frame_time, (int, float)) or not math.isfinite(float(self.frame_time)) or self.frame_time < 0:
            raise ValueError("frame_time must be a finite non-negative number")
        for name in ("headline", "supporting_text", "font_ar"):
            value = getattr(self, name)
            if not isinstance(value, str) or len(value) > _MAX_TEXT or (name != "supporting_text" and not value.strip()):
                raise ValueError(f"{name} must be text up to {_MAX_TEXT} characters" + (" and non-empty" if name != "supporting_text" else ""))
        if self.layout not in LAYOUTS:
            raise ValueError(f"layout must be one of: {', '.join(sorted(LAYOUTS))}")
        if not isinstance(self.palette, dict) or not {"background", "text", "accent"}.issubset(self.palette):
            raise ValueError("palette must include background, text, and accent colors")
        for key, value in self.palette.items():
            if not isinstance(key, str) or not isinstance(value, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
                raise ValueError("palette values must be six-digit hex colors")
        for name in ("readability_score", "curiosity_score", "truthfulness_score", "subject_clarity_score", "brand_fit_score"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or not 0 <= float(value) <= 1:
                raise ValueError(f"{name} must be a finite score between 0 and 1")
        if not isinstance(self.evidence_refs, list) or not self.evidence_refs or any(not isinstance(ref, str) or not ref.strip() for ref in self.evidence_refs):
            raise ValueError("evidence_refs must contain at least one non-empty evidence ID")
        if len(set(self.evidence_refs)) != len(self.evidence_refs):
            raise ValueError("evidence_refs must not contain duplicates")
        if not isinstance(self.text_evidence_refs, dict):
            raise ValueError("text_evidence_refs must map text fields to evidence IDs")
        if set(self.text_evidence_refs) - {"headline", "supporting_text"}:
            raise ValueError("text_evidence_refs may only contain headline and supporting_text")
        for field_name, text in (("headline", self.headline), ("supporting_text", self.supporting_text)):
            refs = self.text_evidence_refs.get(field_name, [])
            if not isinstance(refs, list) or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
                raise ValueError(f"{field_name} evidence association must be a list of non-empty IDs")
            if text.strip() and not refs:
                raise ValueError(f"non-empty {field_name} must be explicitly associated with evidence")
            if any(ref not in self.evidence_refs for ref in refs):
                raise ValueError(f"{field_name} evidence association must be included in evidence_refs")
        if not isinstance(self.user_approved, bool):
            raise ValueError("user_approved must be a boolean")
        return self

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)


def score_cover_candidate(candidate: CoverCandidate) -> float:
    """Return weighted score normalized to [0, 1], using the Sprint 6 weights."""
    candidate.validate()
    components = {
        "readability": candidate.readability_score,
        "truthfulness": candidate.truthfulness_score,
        "subject_clarity": candidate.subject_clarity_score,
        "brand_fit": candidate.brand_fit_score,
        "curiosity": candidate.curiosity_score,
    }
    return sum(float(components[name]) * weight for name, weight in SCORE_WEIGHTS.items())


def _records_from_evidence(evidence: Any) -> list[dict[str, Any]]:
    if evidence is None:
        return []
    if hasattr(evidence, "validate") and callable(evidence.validate):
        evidence.validate()
    if isinstance(evidence, Mapping):
        collections = ("transcript_segments", "scenes", "audio_events", "visual_text", "topics", "claims")
        rows = [row for name in collections for row in evidence.get(name, []) if isinstance(row, Mapping)]
    elif any(hasattr(evidence, name) for name in ("transcript_segments", "scenes")):
        collections = ("transcript_segments", "scenes", "audio_events", "visual_text", "topics", "claims")
        rows = [row for name in collections for row in getattr(evidence, name, []) if isinstance(row, Mapping)]
    elif isinstance(evidence, Iterable) and not isinstance(evidence, (str, bytes)):
        rows = [row for row in evidence if isinstance(row, Mapping)]
    else:
        raise TypeError("evidence must be an EvidenceGraph, mapping, or iterable of evidence records")

    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        ref_id = row.get("ref_id")
        excerpt = row.get("text") or row.get("summary") or row.get("excerpt")
        if not isinstance(ref_id, str) or not ref_id.strip() or not isinstance(excerpt, str) or not excerpt.strip():
            continue
        if ref_id in seen:
            continue
        seen.add(ref_id)
        try:
            start = float(row.get("start", 0.0) or 0.0)
        except (TypeError, ValueError):
            start = 0.0
        if not math.isfinite(start) or start < 0:
            start = 0.0
        records.append({"ref_id": ref_id, "excerpt": excerpt.strip(), "start": start, "index": index})
    return records


def _source_phrase(text: str, limit: int = 96) -> str:
    """Take a bounded exact prefix of source evidence; never paraphrase it."""
    phrase = " ".join(text.split())
    if len(phrase) <= limit:
        return phrase
    prefix = phrase[:limit]
    if " " in prefix:
        prefix = prefix.rsplit(" ", 1)[0]
    return prefix.rstrip(" .،,:؛!?-—")


def generate_cover_candidates(
    evidence: Any,
    *,
    count: int = 3,
    font_ar: str = "Noto Sans Arabic",
) -> list[CoverCandidate]:
    """Create 3-5 unapproved, source-quoted design drafts; return [] without usable evidence."""
    if isinstance(count, bool) or not isinstance(count, int) or not 3 <= count <= 5:
        raise ValueError("count must be between 3 and 5")
    records = _records_from_evidence(evidence)
    usable = [record for record in records if _source_phrase(record["excerpt"])]
    if not usable:
        return []

    layouts = ["left_text", "right_text", "center_stack", "bottom_band", "right_text"]
    palettes = [
        DEFAULT_PALETTE,
        {"background": "#0F172A", "text": "#F8FAFC", "accent": "#FBBF24"},
        {"background": "#172554", "text": "#FFFFFF", "accent": "#FB7185"},
        {"background": "#052E16", "text": "#F0FDF4", "accent": "#4ADE80"},
        {"background": "#3F1D2E", "text": "#FFF7ED", "accent": "#FDBA74"},
    ]
    candidates = []
    for index in range(count):
        source = usable[index % len(usable)]
        headline = _source_phrase(source["excerpt"])
        supporting = ""
        support_ref: str | None = None
        if len(usable) > 1:
            support = usable[(index + 1) % len(usable)]
            if support["ref_id"] != source["ref_id"]:
                supporting = _source_phrase(support["excerpt"], 120)
                support_ref = support["ref_id"]
        refs = [source["ref_id"]]
        text_refs = {"headline": [source["ref_id"]], "supporting_text": []}
        if support_ref:
            refs.append(support_ref)
            text_refs["supporting_text"] = [support_ref]
        candidate = CoverCandidate(
            cover_id=f"cover_{index + 1:02d}", frame_time=source["start"], headline=headline,
            supporting_text=supporting, layout=layouts[index], palette=dict(palettes[index]), font_ar=font_ar,
            readability_score=max(0.35, 1.0 - len(headline) / 180.0), curiosity_score=0.5,
            truthfulness_score=1.0, evidence_refs=refs, subject_clarity_score=0.65,
            brand_fit_score=0.5, text_evidence_refs=text_refs, user_approved=False,
        ).validate()
        candidates.append(candidate)
    return candidates


def _font_path(font_ar: str) -> str | None:
    """Choose only from common installed Arabic-capable font paths; no font is bundled."""
    roots = [
        Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansArabic-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
    ]
    preferred = font_ar.casefold()
    if "dejavu" in preferred:
        roots = [path for path in roots if "dejavu" in str(path).casefold()] + [path for path in roots if "dejavu" not in str(path).casefold()]
    elif "arial" in preferred:
        roots = [path for path in roots if "arial" in str(path).casefold()] + [path for path in roots if "arial" not in str(path).casefold()]
    return next((str(path) for path in roots if path.is_file()), None)


def _text_width(draw: Any, text: str, font: Any, direction: str | None) -> float:
    try:
        return float(draw.textlength(text, font=font, direction=direction)) if direction else float(draw.textlength(text, font=font))
    except (TypeError, ValueError):
        return float(draw.textlength(text, font=font))


def _wrap_lines(draw: Any, text: str, font: Any, max_width: int, direction: str | None) -> list[str]:
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        proposal = f"{line} {word}".strip()
        if line and _text_width(draw, proposal, font, direction) > max_width:
            lines.append(line)
            line = word
        else:
            line = proposal
    if line:
        lines.append(line)
    return lines


def _render_overlay(image: Any, candidate: CoverCandidate, width: int, height: int) -> Any:
    from PIL import Image, ImageDraw, ImageFont

    image = image.convert("RGB")
    # Fit a still to the requested canvas without cropping the original source file.
    from PIL import ImageOps
    image = ImageOps.fit(image, (width, height), method=Image.Resampling.LANCZOS)
    overlay = image.convert("RGBA")
    draw = ImageDraw.Draw(overlay)
    is_rtl = any("\u0600" <= char <= "\u06ff" for char in candidate.headline + candidate.supporting_text)
    has_raqm = bool(getattr(getattr(ImageFont, "core", None), "HAVE_RAQM", False))
    direction = "rtl" if is_rtl and has_raqm else None

    if candidate.layout == "left_text":
        panel = (int(width * 0.045), int(height * 0.12), int(width * 0.60), int(height * 0.88))
        anchor = "ra" if direction == "rtl" else "la"
        x = panel[2] - int(width * 0.035) if direction == "rtl" else panel[0] + int(width * 0.035)
    elif candidate.layout == "right_text":
        panel = (int(width * 0.40), int(height * 0.12), int(width * 0.955), int(height * 0.88))
        anchor = "ra" if direction == "rtl" else "la"
        x = panel[2] - int(width * 0.035) if direction == "rtl" else panel[0] + int(width * 0.035)
    elif candidate.layout == "center_stack":
        panel = (int(width * 0.10), int(height * 0.27), int(width * 0.90), int(height * 0.76))
        anchor = "ma"
        x = width // 2
    else:
        panel = (int(width * 0.04), int(height * 0.58), int(width * 0.96), int(height * 0.95))
        anchor = "ra" if direction == "rtl" else "la"
        x = panel[2] - int(width * 0.035) if direction == "rtl" else panel[0] + int(width * 0.035)

    background = candidate.palette["background"]
    draw.rounded_rectangle(panel, radius=max(10, width // 60), fill=background + "E8")
    draw.rounded_rectangle((panel[0], panel[1], panel[2], panel[1] + max(6, height // 90)), radius=4, fill=candidate.palette["accent"])
    max_text_width = panel[2] - panel[0] - int(width * 0.07)
    base_size = max(24, min(100, int(width * (0.060 if candidate.layout != "bottom_band" else 0.050))))
    font_file = _font_path(candidate.font_ar)

    def load_font(size: int) -> Any:
        if font_file:
            try:
                return ImageFont.truetype(font_file, size)
            except OSError:
                pass
        return ImageFont.load_default(size=size)

    headline_font = load_font(base_size)
    headline_lines = _wrap_lines(draw, candidate.headline, headline_font, max_text_width, direction)
    while len(headline_lines) > 3 and base_size > 24:
        base_size -= 4
        headline_font = load_font(base_size)
        headline_lines = _wrap_lines(draw, candidate.headline, headline_font, max_text_width, direction)
    support_size = max(18, int(base_size * 0.48))
    support_font = load_font(support_size)
    supporting_lines = _wrap_lines(draw, candidate.supporting_text, support_font, max_text_width, direction)[:2] if candidate.supporting_text else []

    content_height = max(1, len(headline_lines)) * int(base_size * 1.25) + len(supporting_lines) * int(support_size * 1.4)
    y = max(panel[1] + int(height * 0.07), (panel[1] + panel[3] - content_height) // 2)
    for line in headline_lines[:3]:
        kwargs = {"anchor": anchor}
        if direction:
            kwargs["direction"] = direction
        draw.text((x, y), line, font=headline_font, fill=candidate.palette["text"], stroke_width=max(1, base_size // 24), stroke_fill="#000000", **kwargs)
        y += int(base_size * 1.25)
    if supporting_lines:
        y += int(support_size * 0.25)
        for line in supporting_lines:
            kwargs = {"anchor": anchor}
            if direction:
                kwargs["direction"] = direction
            draw.text((x, y), line, font=support_font, fill=candidate.palette["accent"], **kwargs)
            y += int(support_size * 1.4)
    return overlay.convert("RGB")


def render_cover_draft(
    candidate: CoverCandidate,
    *,
    output_dir: str | Path,
    video_path: str | Path | None = None,
    image_path: str | Path | None = None,
    ffmpeg_binary: str | None = None,
    width: int = 1280,
    height: int = 720,
) -> Path:
    """Render an unfinalized PNG draft from one video still or supplied image.

    This renderer overlays text and color panels only. It does not remove backgrounds,
    detect objects, or infer which subject should be emphasized.
    """
    candidate.validate()
    if (video_path is None) == (image_path is None):
        raise ValueError("provide exactly one of video_path or image_path")
    for name, value in (("width", width), ("height", height)):
        if isinstance(value, bool) or not isinstance(value, int) or not 320 <= value <= _MAX_DIMENSION:
            raise ValueError(f"{name} must be an integer between 320 and {_MAX_DIMENSION}")
    destination_dir = Path(output_dir).expanduser().resolve()
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = (destination_dir / f"{candidate.cover_id}.png").resolve()
    if destination.parent != destination_dir:
        raise ValueError("draft destination must remain inside output_dir")

    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required to render cover PNG drafts; install Pillow") from exc

    if image_path is not None:
        source_image = Path(image_path).expanduser().resolve()
        if not source_image.is_file():
            raise FileNotFoundError(f"cover source image does not exist: {source_image}")
        if source_image == destination:
            raise ValueError("draft output must not overwrite the supplied source image")
        with Image.open(source_image) as image:
            draft = _render_overlay(image.copy(), candidate, width, height)
    else:
        source_video = Path(video_path).expanduser().resolve()
        if not source_video.is_file():
            raise FileNotFoundError(f"cover source video does not exist: {source_video}")
        ffmpeg = ffmpeg_binary or shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg was not found on PATH")
        with tempfile.NamedTemporaryFile(prefix="jamrig-cover-frame-", suffix=".png", dir=destination_dir, delete=False) as handle:
            frame_path = Path(handle.name)
        try:
            command = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{float(candidate.frame_time):.3f}", "-i", str(source_video), "-frames:v", "1", str(frame_path)]
            result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=120)
            if result.returncode != 0 or not frame_path.is_file() or frame_path.stat().st_size == 0:
                detail = (result.stderr or "no still image was produced")[-2000:]
                raise RuntimeError(f"ffmpeg could not extract cover still: {detail}")
            with Image.open(frame_path) as image:
                draft = _render_overlay(image.copy(), candidate, width, height)
        finally:
            frame_path.unlink(missing_ok=True)

    with tempfile.NamedTemporaryFile(prefix=f".{candidate.cover_id}-", suffix=".png", dir=destination_dir, delete=False) as handle:
        output_temp = Path(handle.name)
    try:
        draft.save(output_temp, format="PNG", optimize=True)
        output_temp.replace(destination)
    finally:
        output_temp.unlink(missing_ok=True)
    return destination
