from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.platform_review import (
    build_platform_approval,
    platform_review_fingerprint,
    save_platform_approvals,
)


def make_output(root: Path, *, draft_path: str = "covers/cover_01.png") -> None:
    (root / "covers").mkdir(parents=True, exist_ok=True)
    (root / "covers" / "cover_01.png").write_bytes(b"png-preview")
    package_dir = root / "publish_packages" / "youtube"
    package_dir.mkdir(parents=True)
    (root / "youtube.mp4").write_bytes(b"video")
    (root / "seo_plan.json").write_text(json.dumps({
        "schema_version": 1,
        "proposals": [
            {"kind": "title", "text": "مراجعة تجربة اللعبة", "source_evidence": ["transcript:1"], "confidence": 0.9, "risk_flags": [], "user_approved": False},
            {"kind": "description", "text": "وصف من المصدر", "source_evidence": ["transcript:1"], "confidence": 0.8, "risk_flags": [], "user_approved": False},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    (root / "cover_plan.json").write_text(json.dumps({
        "schema_version": 1,
        "candidates": [{
            "cover_id": "cover_01", "headline": "مراجعة تجربة اللعبة", "supporting_text": "",
            "evidence_refs": ["transcript:1"], "draft_path": draft_path,
        }],
    }, ensure_ascii=False), encoding="utf-8")
    (root / "processing_report.json").write_text(json.dumps({
        "quality": {"ok": True}, "outputs": {"youtube": str(root / "youtube.mp4")},
    }), encoding="utf-8")
    (package_dir / "publish_package.json").write_text(json.dumps({
        "platform": "youtube", "recommended_video": "youtube.mp4",
        "target": {"aspect_ratio": "16:9", "width": 1920, "height": 1080},
    }), encoding="utf-8")


def test_platform_review_requires_explicit_evidence_backed_selection_and_never_publishes(tmp_path: Path):
    make_output(tmp_path)
    approval = build_platform_approval(
        tmp_path, "youtube", approved_proposal_ids=["title-01", "description-02"],
        selected_cover_id="cover_01", user_confirmed=True,
    )
    assert approval["user_approved"] is True
    assert approval["metadata"]["title"]["source_evidence"] == ["transcript:1"]
    assert approval["cover"]["draft_path"] == "covers/cover_01.png"
    assert approval["auto_upload"] is False
    assert approval["publish_ready"] is False
    assert approval["blockers"] == ["platform_upload_not_implemented"]


def test_platform_review_withholds_approval_without_explicit_confirmation(tmp_path: Path):
    make_output(tmp_path)
    approval = build_platform_approval(
        tmp_path, "youtube", approved_proposal_ids=["title-01"],
        selected_cover_id="cover_01", user_confirmed=False,
    )
    assert approval["user_approved"] is False
    assert "platform_review_not_confirmed" in approval["blockers"]
    assert approval["publish_ready"] is False


def test_platform_review_rejects_unknown_proposals_and_external_cover_files(tmp_path: Path):
    make_output(tmp_path)
    with pytest.raises(ValueError, match="Unknown SEO proposal"):
        build_platform_approval(
            tmp_path, "youtube", approved_proposal_ids=["title-99"],
            selected_cover_id="cover_01", user_confirmed=True,
        )
    with pytest.raises(ValueError, match="inside the output folder"):
        outside_root = tmp_path / "external"
        outside_root.mkdir()
        make_output(outside_root, draft_path="../outside.png")
        build_platform_approval(
            outside_root, "youtube", approved_proposal_ids=["title-01"],
            selected_cover_id="cover_01", user_confirmed=True,
        )


def test_platform_review_file_is_atomic_contract_and_keeps_upload_disabled(tmp_path: Path):
    make_output(tmp_path)
    approval = build_platform_approval(
        tmp_path, "youtube", approved_proposal_ids=["title-01"],
        selected_cover_id="cover_01", user_confirmed=True,
    )
    path = save_platform_approvals(tmp_path, {"youtube": approval})
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["platforms"]["youtube"]["auto_upload"] is False
    assert saved["platforms"]["youtube"]["publish_ready"] is False
    assert not list(tmp_path.glob(".platform-reviews-*.json"))


def test_platform_review_fingerprint_rejects_external_video_paths(tmp_path: Path):
    make_output(tmp_path)
    with pytest.raises(ValueError, match="inside the output folder"):
        platform_review_fingerprint(tmp_path, "youtube", "../outside.mp4")
