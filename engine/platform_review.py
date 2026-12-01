from __future__ import annotations

import json
import hashlib
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


SUPPORTED_PLATFORMS = {"youtube", "tiktok", "facebook", "instagram"}


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read valid JSON from {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return value


def _relative_existing_file(root: Path, value: Any, field: str) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value)
    if not path.is_absolute():
        path = root / path
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError(f"{field} must refer to a file inside the output folder")
    if not resolved.is_file():
        return None
    return resolved.relative_to(root.resolve()).as_posix()


def platform_review_fingerprint(root: str | Path, platform: str, video_path: str | None = None) -> str:
    """Fingerprint the review inputs without reading large rendered video contents."""
    directory = Path(root).expanduser().resolve()
    digest = hashlib.sha256()
    for relative in (
        "seo_plan.json",
        "cover_plan.json",
        "processing_report.json",
        f"publish_packages/{platform}/publish_package.json",
    ):
        path = directory / relative
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    if video_path is not None:
        if not isinstance(video_path, str) or not video_path.strip():
            raise ValueError("recommended_video must be a non-empty path string")
        video = Path(video_path)
        if not video.is_absolute():
            video = directory / video
        video = video.resolve()
        if not video.is_relative_to(directory):
            raise ValueError("recommended_video must refer to a file inside the output folder")
        stat = video.stat()
        digest.update(video.relative_to(directory).as_posix().encode("utf-8"))
        digest.update(f"\0{stat.st_size}\0{stat.st_mtime_ns}".encode("ascii"))
    return digest.hexdigest()


def build_platform_approval(
    output_dir: str | Path,
    platform: str,
    *,
    approved_proposal_ids: list[str],
    selected_cover_id: str | None,
    user_confirmed: bool,
) -> dict[str, Any]:
    """Create a review record for one platform; never enables uploading or publishing."""
    if platform not in SUPPORTED_PLATFORMS:
        raise ValueError(f"Unsupported platform: {platform}")
    if not isinstance(user_confirmed, bool):
        raise ValueError("user_confirmed must be a boolean")
    root = Path(output_dir).expanduser().resolve()
    seo = _read_json(root / "seo_plan.json")
    covers = _read_json(root / "cover_plan.json")
    report = _read_json(root / "processing_report.json")
    packages = _read_json(root / "publish_packages" / platform / "publish_package.json")
    if packages.get("platform") != platform:
        raise ValueError("Platform package does not match the selected platform")

    proposals = seo.get("proposals")
    candidates = covers.get("candidates")
    if not isinstance(proposals, list) or not isinstance(candidates, list):
        raise ValueError("SEO or cover plan has an invalid structure")
    proposal_map = {
        f"{row.get('kind', 'proposal')}-{index + 1:02d}": row
        for index, row in enumerate(proposals)
        if isinstance(row, Mapping)
    }
    selected_ids = list(dict.fromkeys(approved_proposal_ids))
    unknown_ids = sorted(set(selected_ids) - proposal_map.keys())
    if unknown_ids:
        raise ValueError(f"Unknown SEO proposal ID(s): {', '.join(unknown_ids)}")
    approved_proposals = []
    for proposal_id in selected_ids:
        row = proposal_map[proposal_id]
        refs = row.get("source_evidence")
        text = row.get("text")
        if not isinstance(text, str) or not text.strip() or not isinstance(refs, list) or not refs:
            raise ValueError(f"SEO proposal {proposal_id} is missing text or evidence citations")
        approved_proposals.append({
            "proposal_id": proposal_id,
            "kind": str(row.get("kind", "")),
            "text": text,
            "source_evidence": [str(ref) for ref in refs],
            "confidence": row.get("confidence"),
            "risk_flags": list(row.get("risk_flags") or []),
            "user_approved": True,
        })

    selected_cover = None
    if selected_cover_id:
        candidate = next((row for row in candidates if isinstance(row, Mapping) and row.get("cover_id") == selected_cover_id), None)
        if candidate is None:
            raise ValueError(f"Unknown cover candidate: {selected_cover_id}")
        refs = candidate.get("evidence_refs")
        if not isinstance(refs, list) or not refs:
            raise ValueError("Selected cover has no evidence citations")
        draft_path = _relative_existing_file(root, candidate.get("draft_path"), "draft_path")
        if draft_path is None:
            raise ValueError("Selected cover preview is missing or outside the output folder")
        selected_cover = {
            "cover_id": selected_cover_id,
            "draft_path": draft_path,
            "headline": candidate.get("headline", ""),
            "supporting_text": candidate.get("supporting_text", ""),
            "evidence_refs": [str(ref) for ref in refs],
            "user_approved": True,
        }

    outputs = report.get("outputs") if isinstance(report.get("outputs"), dict) else {}
    video_asset = _relative_existing_file(root, outputs.get(platform), "recommended_video")
    manifest_video = packages.get("recommended_video")
    if video_asset is None and manifest_video:
        video_asset = _relative_existing_file(root, manifest_video, "recommended_video")

    selected_title = next((item for item in approved_proposals if item["kind"] == "title"), None)
    selected_description = next((item for item in approved_proposals if item["kind"] == "description"), None)
    selected_keywords = [item for item in approved_proposals if item["kind"] in {"keyword", "hashtag"}]
    quality_ok = bool((report.get("quality") or {}).get("ok"))
    blockers: list[str] = []
    if video_asset is None:
        blockers.append("no_rendered_video_asset")
    if not quality_ok:
        blockers.append("render_quality_requires_review")
    if selected_title is None:
        blockers.append("no_user_approved_title")
    if selected_cover is None:
        blockers.append("no_user_approved_cover")
    if not user_confirmed:
        blockers.append("platform_review_not_confirmed")
    # JAMRIG intentionally does not publish or upload; this remains a blocker even
    # after the user approves their local review record.
    blockers.append("platform_upload_not_implemented")

    target = packages.get("target") if isinstance(packages.get("target"), dict) else {}
    return {
        "schema_version": 1,
        "platform": platform,
        "target": target,
        "recommended_video": video_asset,
        "metadata": {
            "title": selected_title,
            "description": selected_description,
            "keywords": selected_keywords,
        },
        "cover": selected_cover,
        "quality_ok_at_review": quality_ok,
        "user_approved": bool(user_confirmed and selected_title and selected_cover),
        "auto_upload": False,
        "publish_ready": False,
        "blockers": blockers,
        "review_fingerprint": platform_review_fingerprint(root, platform, video_asset),
        "reviewed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def save_platform_approvals(output_dir: str | Path, approvals: Mapping[str, dict[str, Any]]) -> Path:
    """Atomically save independent platform review records next to their package manifests."""
    root = Path(output_dir).expanduser().resolve()
    if not isinstance(approvals, Mapping) or not approvals:
        raise ValueError("At least one platform review is required")
    rows: dict[str, dict[str, Any]] = {}
    for platform, approval in approvals.items():
        if platform not in SUPPORTED_PLATFORMS or not isinstance(approval, dict):
            raise ValueError(f"Invalid platform review: {platform}")
        if approval.get("platform") != platform:
            raise ValueError(f"Platform key does not match review record: {platform}")
        if approval.get("auto_upload") is not False or approval.get("publish_ready") is not False:
            raise ValueError("Local review records must never enable upload or publishing")
        rows[platform] = approval
    target = root / "platform_reviews.json"
    payload = {"schema_version": 1, "platforms": rows}
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".platform-reviews-", suffix=".json", dir=root)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target
