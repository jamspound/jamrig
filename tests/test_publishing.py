from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.publishing import build_platform_packages


def test_platform_package_manifest_is_review_only_and_references_local_assets(tmp_path: Path):
    (tmp_path / "youtube.mp4").write_bytes(b"video")
    (tmp_path / "promo.mp4").write_bytes(b"short")
    (tmp_path / "captions.srt").write_text("", encoding="utf-8")
    (tmp_path / "seo.json").write_text(json.dumps({"proposals": [{"kind": "title"}]}), encoding="utf-8")
    (tmp_path / "covers.json").write_text(json.dumps({"candidates": [{"cover_id": "cover_01"}]}), encoding="utf-8")

    result = build_platform_packages(
        tmp_path, ["youtube"],
        {"youtube": tmp_path / "youtube.mp4", "promo": tmp_path / "promo.mp4"},
        seo_plan_path=tmp_path / "seo.json", cover_plan_path=tmp_path / "covers.json",
        captions_path=tmp_path / "captions.srt", quality_ok=True,
    )
    target = Path(result["youtube"])
    payload = json.loads(target.read_text(encoding="utf-8"))

    assert payload["recommended_video"] == "youtube.mp4"
    assert payload["short_edits"] == [{"type": "promo", "path": "promo.mp4"}]
    assert payload["auto_upload"] is False
    assert payload["user_approved"] is False
    assert payload["publish_ready"] is False
    assert "metadata_proposals_require_human_approval" in payload["blockers"]
    assert "cover_candidates_require_human_selection" in payload["blockers"]


def test_empty_plans_report_missing_evidence_instead_of_approval_blockers(tmp_path: Path):
    (tmp_path / "youtube.mp4").write_bytes(b"video")
    (tmp_path / "seo.json").write_text(json.dumps({"proposals": []}), encoding="utf-8")
    (tmp_path / "covers.json").write_text(json.dumps({"candidates": []}), encoding="utf-8")

    result = build_platform_packages(
        tmp_path, ["youtube"], {"youtube": tmp_path / "youtube.mp4"},
        seo_plan_path=tmp_path / "seo.json", cover_plan_path=tmp_path / "covers.json",
        quality_ok=True,
    )
    payload = json.loads(Path(result["youtube"]).read_text(encoding="utf-8"))
    assert "no_evidence_backed_metadata_available" in payload["blockers"]
    assert "no_cover_candidates_available" in payload["blockers"]
    assert "metadata_proposals_require_human_approval" not in payload["blockers"]
    assert "cover_candidates_require_human_selection" not in payload["blockers"]


def test_platform_package_rejects_unknown_platform_and_out_of_root_assets(tmp_path: Path):
    with pytest.raises(ValueError, match="Unsupported publishing platforms"):
        build_platform_packages(tmp_path, ["unknown"], {})

    outside = tmp_path.parent / "outside.mp4"
    outside.write_bytes(b"external")
    with pytest.raises(ValueError, match="inside the output directory"):
        build_platform_packages(tmp_path, ["youtube"], {"youtube": outside})


def test_package_schema_is_valid_and_forbids_auto_upload():
    from jsonschema import Draft202012Validator

    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "publish_package.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert schema["properties"]["auto_upload"] == {"const": False}
