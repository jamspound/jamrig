from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "default": {
        "palette": {"primary": "#FFFFFF", "secondary": "#DCE6F2", "accent": "#F2B84B", "background": "#101820"},
        "arabic_font": "Noto Sans Arabic", "latin_font": "Arial",
        "caption_position": "bottom_safe", "caption_color": "#FFFFFF", "caption_outline": "#101010",
        "overlay_color": "#FFFFFF", "overlay_background": "#101820", "caption_size_ratio": 0.022,
        "logo_policy": {"position": "top_right", "opacity": 0.85, "scale": 0.16, "margin": 48},
    },
    "high_contrast": {
        "palette": {"primary": "#FFFFFF", "secondary": "#FFFFFF", "accent": "#FFFF00", "background": "#000000"},
        "arabic_font": "Noto Sans Arabic", "latin_font": "Arial",
        "caption_position": "bottom_safe", "caption_color": "#FFFFFF", "caption_outline": "#000000",
        "overlay_color": "#FFFFFF", "overlay_background": "#000000", "caption_size_ratio": 0.025,
        "logo_policy": {"position": "top_right", "opacity": 0.9, "scale": 0.16, "margin": 52},
    },
    "cinematic": {
        "palette": {"primary": "#FFF8E8", "secondary": "#D9D4CC", "accent": "#E9A857", "background": "#171514"},
        "arabic_font": "Noto Sans Arabic", "latin_font": "Arial",
        "caption_position": "bottom_safe", "caption_color": "#FFF8E8", "caption_outline": "#161311",
        "overlay_color": "#FFF8E8", "overlay_background": "#171514", "caption_size_ratio": 0.021,
        "logo_policy": {"position": "top_right", "opacity": 0.78, "scale": 0.14, "margin": 48},
    },
}

CATEGORY_ACCENTS = {
    "gaming": "#63E6BE", "finance": "#F2B84B", "business": "#73A7FF",
    "education": "#B99BFF", "travel": "#58D8E8", "food": "#FF8A65",
}


def _rgb(value: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        raise ValueError(f"Invalid color: {value!r}; expected #RRGGBB")
    try:
        return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))  # type: ignore[return-value]
    except ValueError as exc:
        raise ValueError(f"Invalid color: {value!r}; expected #RRGGBB") from exc


def _luminance(color: str) -> float:
    channels = []
    for component in _rgb(color):
        normalized = component / 255
        channels.append(normalized / 12.92 if normalized <= 0.04045 else ((normalized + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(first: str, second: str) -> float:
    a, b = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (a + 0.05) / (b + 0.05)


@dataclass
class StyleSystem:
    style_id: str
    palette: dict[str, str]
    arabic_font: str
    latin_font: str
    caption_position: str
    caption_color: str
    caption_outline: str
    overlay_color: str
    overlay_background: str
    caption_size_ratio: float
    logo_policy: dict[str, Any] = field(default_factory=dict)
    safe_margins: dict[str, int] = field(default_factory=lambda: {"horizontal": 42, "vertical": 60})
    transition_policy: str = "none"
    effect_policy: list[str] = field(default_factory=lambda: ["fade", "soft_grade"])

    def validate(self) -> "StyleSystem":
        if self.style_id not in STYLE_PRESETS:
            raise ValueError(f"Unknown style preset: {self.style_id}")
        if self.caption_position not in {"top_safe", "bottom_safe"}:
            raise ValueError("caption_position must be top_safe or bottom_safe")
        for family in (self.arabic_font, self.latin_font):
            if not isinstance(family, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}", family):
                raise ValueError("Font family contains unsupported characters")
        if not isinstance(self.palette, dict) or set(self.palette) != {"primary", "secondary", "accent", "background"}:
            raise ValueError("palette must define primary, secondary, accent, and background colors")
        for color in [*self.palette.values(), self.caption_color, self.caption_outline,
                      self.overlay_color, self.overlay_background]:
            _rgb(color)
        if isinstance(self.caption_size_ratio, bool) or not isinstance(self.caption_size_ratio, (int, float)):
            raise ValueError("caption_size_ratio must be numeric")
        ratio = float(self.caption_size_ratio)
        if not math.isfinite(ratio) or not 0.012 <= ratio <= 0.04:
            raise ValueError("caption_size_ratio must be between 0.012 and 0.04")
        if contrast_ratio(self.caption_color, self.caption_outline) < 4.5:
            raise ValueError("Caption foreground/outline contrast must be at least WCAG 4.5:1")
        if contrast_ratio(self.overlay_color, self.overlay_background) < 4.5:
            raise ValueError("Overlay foreground/background contrast must be at least WCAG 4.5:1")
        if not isinstance(self.logo_policy, dict) or set(self.logo_policy) - {"position", "opacity", "scale", "margin"}:
            raise ValueError("logo_policy contains unsupported fields")
        raw_opacity = self.logo_policy.get("opacity", 0.85)
        raw_scale = self.logo_policy.get("scale", 0.16)
        if (isinstance(raw_opacity, bool) or not isinstance(raw_opacity, (int, float))
                or isinstance(raw_scale, bool) or not isinstance(raw_scale, (int, float))):
            raise ValueError("Logo opacity and scale must be numeric values")
        opacity = float(raw_opacity)
        scale = float(raw_scale)
        if not 0 <= opacity <= 1 or not 0.05 <= scale <= 0.35:
            raise ValueError("Logo opacity or scale is outside the supported range")
        if self.logo_policy.get("position", "top_right") not in {
            "top_left", "top_right", "bottom_left", "bottom_right"
        }:
            raise ValueError("Unsupported logo position")
        logo_margin = self.logo_policy.get("margin", 48)
        if isinstance(logo_margin, bool) or not isinstance(logo_margin, int) or not 0 <= logo_margin <= 500:
            raise ValueError("logo margin must be an integer from 0 to 500")
        if self.transition_policy != "none":
            raise ValueError("Transitions are not implemented by this short renderer")
        if (not isinstance(self.effect_policy, list)
                or not all(isinstance(item, str) for item in self.effect_policy)
                or set(self.effect_policy) - {"fade", "soft_grade"}
                or len(self.effect_policy) != len(set(self.effect_policy))):
            raise ValueError("effect_policy may only contain renderer-supported effects")
        if not isinstance(self.safe_margins, dict) or set(self.safe_margins) != {"horizontal", "vertical"}:
            raise ValueError("safe_margins must define horizontal and vertical values")
        if any(isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 1000
               for value in self.safe_margins.values()):
            raise ValueError("safe_margins must be integer pixels from 0 to 1000")
        return self

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)

    @property
    def overlay_position(self) -> str:
        return "bottom_safe" if self.caption_position == "top_safe" else "top_safe"

    def subtitle_force_style(self, width: int, height: int, *, overlay: bool = False) -> str:
        if width < 1 or height < 1:
            raise ValueError("Render dimensions must be positive")
        scale = max(0.65, min(2.0, height / 1920))
        if overlay:
            size = max(18, int(round(28 * scale)))
            alignment = 2 if self.overlay_position == "bottom_safe" else 8
            margin = max(20, int(round(self.safe_margins["vertical"] * height / 1080)))
            foreground = self.overlay_color
            outline = self.overlay_background
            border = 3
            thickness = max(1, int(round(height / 1440)))
        else:
            size = max(18, int(round(42 * scale * self.caption_size_ratio / 0.022)))
            alignment = 8 if self.caption_position == "top_safe" else 2
            margin = max(24, int(round(self.safe_margins["vertical"] * height / 1080)))
            foreground = self.caption_color
            outline = self.caption_outline
            border = 1
            thickness = max(1, int(round(height / 640)))
        # ASS colors use &HAABBGGRR; alpha is intentionally opaque.
        primary = _ass_color(foreground)
        outline_color = _ass_color(outline)
        return (
            f"FontName={self.arabic_font},FontSize={size},PrimaryColour={primary},"
            f"OutlineColour={outline_color},BorderStyle={border},Outline={thickness},"
            f"Shadow=0,Alignment={alignment},MarginL={max(20, int(self.safe_margins['horizontal'] * width / 1080))},"
            f"MarginR={max(20, int(self.safe_margins['horizontal'] * width / 1080))},MarginV={margin},Bold=1"
        )


def _ass_color(value: str) -> str:
    r, g, b = _rgb(value)
    return f"&H00{b:02X}{g:02X}{r:02X}"


def build_style_system(
    style_id: str = "default", config: dict[str, Any] | str | Path | None = None,
    *, category: str | None = None,
) -> StyleSystem:
    if style_id not in STYLE_PRESETS:
        raise ValueError(f"Unknown style preset: {style_id}")
    data = dict(STYLE_PRESETS[style_id])
    allowed = {"palette", "arabic_font", "latin_font", "caption_position", "caption_color",
               "caption_outline", "overlay_color", "overlay_background", "caption_size_ratio",
               "logo_policy", "safe_margins"}
    if config is not None:
        if isinstance(config, (str, Path)):
            raw = json.loads(Path(config).read_text(encoding="utf-8"))
        else:
            raw = config
        if not isinstance(raw, dict):
            raise ValueError("Style config must be a JSON object")
        unknown = set(raw) - allowed
        if unknown:
            raise ValueError(f"Unsupported style config keys: {', '.join(sorted(unknown))}")
        for key, value in raw.items():
            if key == "palette":
                if not isinstance(value, dict) or set(value) - {"primary", "secondary", "accent", "background"}:
                    raise ValueError("palette may only override primary, secondary, accent, and background")
                data[key] = {**data[key], **value}
            elif key == "logo_policy":
                if not isinstance(value, dict) or set(value) - {"position", "opacity", "scale", "margin"}:
                    raise ValueError("Unsupported logo_policy fields")
                data[key] = {**data[key], **value}
            elif key == "safe_margins":
                if not isinstance(value, dict) or set(value) - {"horizontal", "vertical"}:
                    raise ValueError("safe_margins only supports horizontal and vertical")
                data[key] = {**data.get(key, {"horizontal": 42, "vertical": 60}), **value}
            else:
                data[key] = value
    if category:
        accent = CATEGORY_ACCENTS.get(category.casefold())
        if accent:
            data["palette"] = {**data["palette"], "accent": accent}
    style = StyleSystem(style_id=style_id, **data)
    return style.validate()


def resolve_font(preferred: str, *, platform: str | None = None) -> tuple[str, str | None]:
    """Return an available font family and a user-visible fallback warning, if needed."""
    platform = (platform or os.name).lower()
    fallbacks = [preferred, "Noto Sans Arabic", "Arial", "DejaVu Sans"]
    if platform == "nt" or platform.startswith("win"):
        font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        installed = {path.stem.casefold() for path in font_dir.glob("*.ttf")} | {
            path.stem.casefold() for path in font_dir.glob("*.otf")
        }
        for family in fallbacks:
            if family.casefold().replace(" ", "") in {name.replace(" ", "") for name in installed}:
                return family, None if family == preferred else f"font_fallback:{preferred}->{family}"
        return "Arial", f"font_fallback:{preferred}->Arial; Windows font discovery found no preferred family"
    fc_match = shutil.which("fc-match")
    if fc_match:
        result = subprocess.run(
            [fc_match, "-f", "%{family}", preferred], capture_output=True, text=True, timeout=5
        )
        resolved = result.stdout.strip().split(",", 1)[0].strip()
        if result.returncode == 0 and resolved:
            if resolved.casefold() == preferred.casefold():
                return preferred, None
            return resolved, f"font_fallback:{preferred}->{resolved}"
        return "DejaVu Sans", f"font_fallback:{preferred}->DejaVu Sans"
    return preferred, "font_check_unavailable: fontconfig is not installed; requested family retained"
