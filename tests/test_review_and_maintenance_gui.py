from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from app.gui import MainWindow
from app.maintenance_dialog import LABELS as MAINTENANCE_LABELS, MaintenanceDialog
from app.review_dialog import CoverSeoReviewDialog


def _app():
    return QApplication.instance() or QApplication([])


def _review_output(root):
    from PIL import Image

    (root / "covers").mkdir(parents=True)
    Image.new("RGB", (640, 360), "#335577").save(root / "covers" / "cover_01.png")
    package_dir = root / "publish_packages" / "youtube"
    package_dir.mkdir(parents=True)
    (root / "youtube.mp4").write_bytes(b"video")
    (root / "seo_plan.json").write_text(json.dumps({
        "schema_version": 1,
        "proposals": [
            {"kind": "title", "text": "مراجعة لعبة", "source_evidence": ["transcript:1"], "confidence": 0.9, "risk_flags": [], "user_approved": False},
            {"kind": "description", "text": "وصف حرفي", "source_evidence": ["transcript:1"], "confidence": 0.8, "risk_flags": [], "user_approved": False},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    (root / "cover_plan.json").write_text(json.dumps({
        "schema_version": 1, "candidates": [{
            "cover_id": "cover_01", "headline": "مراجعة لعبة", "supporting_text": "",
            "evidence_refs": ["transcript:1"], "draft_path": "covers/cover_01.png",
        }],
    }, ensure_ascii=False), encoding="utf-8")
    (root / "processing_report.json").write_text(json.dumps({"quality": {"ok": True}, "outputs": {"youtube": "youtube.mp4"}}), encoding="utf-8")
    (package_dir / "publish_package.json").write_text(json.dumps({
        "platform": "youtube", "label": "YouTube", "recommended_video": "youtube.mp4",
        "target": {"aspect_ratio": "16:9", "width": 1920, "height": 1080},
        "user_approved": False, "auto_upload": False, "publish_ready": False,
    }), encoding="utf-8")


def test_main_window_exposes_review_and_maintenance_actions():
    _app()
    settings = QSettings("AutoCutAI", "AutoCutAIStudio")
    old_language = settings.value("language")
    settings.setValue("language", "ar")
    window = MainWindow()
    assert window.review_button.objectName() == "reviewCoverSeoButton"
    assert window.review_button.text() == "مراجعة الغلاف وSEO"
    assert window.maintenance_button.text() == "الصيانة والإصلاح"
    window._toggle_language()
    assert window.review_button.text() == "Review cover & SEO"
    assert window.maintenance_button.text() == "Maintenance & Repair"
    window.close()
    if old_language is None:
        settings.remove("language")
    else:
        settings.setValue("language", old_language)


def test_review_dialog_saves_explicit_platform_approval_without_enabling_upload(tmp_path, monkeypatch):
    _review_output(tmp_path)
    _app()
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    dialog = CoverSeoReviewDialog(tmp_path, "ar")
    assert dialog.cover_combo.currentData() == "cover_01"
    assert not dialog.cover_preview.pixmap().isNull()
    dialog.seo_list.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.platform_checks["youtube"].setChecked(True)

    dialog._save()
    saved = json.loads((tmp_path / "platform_reviews.json").read_text(encoding="utf-8"))
    approval = saved["platforms"]["youtube"]
    assert approval["user_approved"] is True
    assert approval["metadata"]["title"]["text"] == "مراجعة لعبة"
    assert approval["cover"]["user_approved"] is True
    assert approval["auto_upload"] is False
    assert approval["publish_ready"] is False
    package = json.loads((tmp_path / "publish_packages/youtube/publish_package.json").read_text(encoding="utf-8"))
    assert package["user_approved"] is False
    assert package["auto_upload"] is False
    assert package["publish_ready"] is False

    (tmp_path / "youtube.mp4").write_bytes(b"video changed")
    reopened = CoverSeoReviewDialog(tmp_path, "ar")
    assert not reopened.platform_checks["youtube"].isChecked()
    assert "أعد المراجعة" in reopened.platform_checks["youtube"].text()


def test_maintenance_dialog_has_required_buttons_and_diagnostic_report(tmp_path, monkeypatch):
    import app.maintenance_dialog as maintenance

    class FakeOllama:
        def __init__(self, timeout=0):
            pass
        def is_available(self):
            return False

    monkeypatch.setattr(maintenance, "OllamaLocalClient", FakeOllama)
    monkeypatch.setattr(maintenance.shutil, "which", lambda _name: None)
    monkeypatch.setattr(maintenance, "has_whisper_weights", lambda _path: False)
    monkeypatch.setattr(maintenance, "user_data_dir", lambda: tmp_path)
    monkeypatch.setattr("engine.styles.resolve_font", lambda name: (name, None))
    dialog = MaintenanceDialog("ar")
    assert dialog.update_button.objectName() == "update_application_button"
    assert dialog.repair_button.objectName() == "maintenance_repair_button"
    assert dialog.diagnose_button.objectName() == "diagnose_button"
    assert dialog.diagnostic_report["application"] == "JAMRIG"
    assert MAINTENANCE_LABELS["ar"]["update_note"].find("لا يوجد") >= 0
    dialog.close()
