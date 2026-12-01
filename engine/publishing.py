from __future__ import annotations

import json
from pathlib import Path
from typing import Any


PLATFORM_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "platforms.json"


def _relative_asset(path: str | Path | None, root: Path) -> str | None:
    if path is None:
        return None
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        return None
    try:
        return resolved.relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"Publishing asset must be inside the output directory: {resolved}") from exc


def _plan_has_items(path: str | Path | None, key: str) -> bool:
    if path is None:
        return False
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    items = payload.get(key) if isinstance(payload, dict) else None
    return isinstance(items, list) and bool(items)


def build_platform_packages(
    output_dir: str | Path,
    platforms: list[str],
    outputs: dict[str, str | Path],
    *,
    seo_plan_path: str | Path | None = None,
    cover_plan_path: str | Path | None = None,
    captions_path: str | Path | None = None,
    quality_ok: bool = False,
) -> dict[str, str]:
    """Write review-only platform package manifests; never uploads or copies source media."""
    root = Path(output_dir).expanduser().resolve()
    config = json.loads(PLATFORM_CONFIG.read_text(encoding="utf-8"))
    unknown = sorted(set(platforms) - set(config))
    if unknown:
        raise ValueError(f"Unsupported publishing platforms: {', '.join(unknown)}")
    seo_ref = _relative_asset(seo_plan_path, root)
    cover_ref = _relative_asset(cover_plan_path, root)
    caption_ref = _relative_asset(captions_path, root)
    has_seo_proposals = _plan_has_items(seo_plan_path, "proposals")
    has_cover_candidates = _plan_has_items(cover_plan_path, "candidates")
    short_names = ("promo_hook", "promo", "story")
    written: dict[str, str] = {}
    for platform in platforms:
        platform_video = _relative_asset(outputs.get(platform), root)
        shorts = [
            {"type": name, "path": _relative_asset(outputs.get(name), root)}
            for name in short_names if outputs.get(name) and _relative_asset(outputs.get(name), root)
        ]
        blockers: list[str] = []
        if not platform_video and not shorts:
            blockers.append("no_rendered_video_assets")
        if not quality_ok:
            blockers.append("render_quality_requires_review")
        if seo_ref and has_seo_proposals:
            blockers.append("metadata_proposals_require_human_approval")
        else:
            blockers.append("no_evidence_backed_metadata_available")
        if cover_ref and has_cover_candidates:
            blockers.append("cover_candidates_require_human_selection")
        else:
            blockers.append("no_cover_candidates_available")
        payload: dict[str, Any] = {
            "schema_version": 1,
            "platform": platform,
            "label": config[platform]["label"],
            "recommended_video": platform_video,
            "short_edits": shorts,
            "captions": caption_ref,
            "seo_plan": seo_ref,
            "cover_plan": cover_ref,
            "target": {
                "aspect_ratio": config[platform]["aspect_ratio"],
                "width": config[platform]["width"],
                "height": config[platform]["height"],
            },
            "user_approved": False,
            "auto_upload": False,
            "publish_ready": False,
            "blockers": blockers,
            "notes": [
                "This manifest only organizes local assets and review references.",
                "No platform API, account, or upload action is invoked.",
                "Do not publish translated captions or metadata until explicitly reviewed and approved.",
            ],
        }
        package_dir = root / "publish_packages" / platform
        package_dir.mkdir(parents=True, exist_ok=True)
        target = package_dir / "publish_package.json"
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        written[platform] = str(target)
    return written
