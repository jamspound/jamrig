from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from engine.platform_review import (
    build_platform_approval,
    platform_review_fingerprint,
    save_platform_approvals,
)


LABELS = {
    "ar": {
        "title": "مراجعة الغلاف وبيانات النشر",
        "intro": "اختر غلافًا ووافق صراحةً على الاقتراحات المستندة إلى الأدلة. تُحفظ الموافقات محليًا لكل منصة؛ لا يتم رفع أو نشر أي ملف.",
        "cover_tab": "الغلاف",
        "seo_tab": "العنوان وSEO",
        "platform_tab": "مراجعة المنصات",
        "select_cover": "اختر مسودة غلاف",
        "missing_preview": "معاينة الغلاف غير موجودة.",
        "seo_hint": "علّم فقط النصوص التي راجعتها. كل اقتراح مرتبط بمعرّف دليل؛ راجع إشارات المخاطر قبل الموافقة.",
        "platform_hint": "التأشير يعني أنك راجعت الحزمة المحلية لهذه المنصة. سيظل الرفع التلقائي والنشر معطّلين.",
        "save": "حفظ الموافقات",
        "close": "إغلاق",
        "saved": "حُفظت موافقات المراجعة في:\n{path}\n\nالرفع والنشر الآليان ما زالا معطّلين.",
        "save_error": "تعذر حفظ المراجعة: {error}",
        "missing_title": "وافق على عنوان واحد على الأقل قبل حفظ المراجعة.",
        "missing_cover": "اختر مسودة غلاف موجودة قبل حفظ المراجعة.",
        "missing_platform": "اختر منصة واحدة على الأقل للمراجعة.",
        "no_data": "لا توجد ملفات SEO/غلاف في مجلد النتائج. شغّل المعالجة أولًا.",
        "title_kind": "عنوان",
        "description_kind": "وصف",
        "keyword_kind": "كلمة مفتاحية",
        "hashtag_kind": "وسم",
        "hook_kind": "Hook",
        "cover_text_kind": "نص الغلاف",
        "risk": "مخاطر",
        "evidence": "الأدلة",
        "cover": "غلاف",
        "stale": " — تغيرت ملفات المعالجة منذ المراجعة السابقة؛ أعد المراجعة.",
        "original_video_missing": "لا توجد نسخة فيديو مصدّرة لهذه المنصة بعد.",
    },
    "en": {
        "title": "Cover & publishing review",
        "intro": "Select a cover and explicitly approve evidence-grounded proposals. Reviews are saved locally per platform; no file is uploaded or published.",
        "cover_tab": "Cover",
        "seo_tab": "Title & SEO",
        "platform_tab": "Platform review",
        "select_cover": "Select a cover draft",
        "missing_preview": "Cover preview is missing.",
        "seo_hint": "Check only text you reviewed. Each proposal cites evidence IDs; review risk flags before approval.",
        "platform_hint": "Checking a platform records your review of its local package. Automatic upload and publishing remain disabled.",
        "save": "Save approvals",
        "close": "Close",
        "saved": "Review approvals saved to:\n{path}\n\nAutomatic upload and publishing remain disabled.",
        "save_error": "Could not save review: {error}",
        "missing_title": "Approve at least one title before saving the review.",
        "missing_cover": "Select an existing cover draft before saving the review.",
        "missing_platform": "Select at least one platform to review.",
        "no_data": "No SEO/cover plans are present in the output folder. Run processing first.",
        "title_kind": "Title",
        "description_kind": "Description",
        "keyword_kind": "Keyword",
        "hashtag_kind": "Hashtag",
        "hook_kind": "Hook",
        "cover_text_kind": "Cover text",
        "risk": "Risk flags",
        "evidence": "Evidence",
        "cover": "Cover",
        "stale": " — processing files changed since the previous review; review again.",
        "original_video_missing": "No rendered video for this platform was found.",
    },
}


PLATFORMS = ("youtube", "tiktok", "facebook", "instagram")


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


class CoverSeoReviewDialog(QDialog):
    """Human review UI; saving decisions never enables direct publishing."""

    def __init__(self, output_dir: str | Path, language: str = "ar", parent=None):
        super().__init__(parent)
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.language = language if language in LABELS else "en"
        self.text = LABELS[self.language]
        self.proposals: list[dict[str, Any]] = []
        self.candidates: list[dict[str, Any]] = []
        self.setWindowTitle(self.text["title"])
        self.setMinimumSize(780, 640)
        self._load_inputs()
        self._build_ui()

    def _load_inputs(self) -> None:
        seo_path = self.output_dir / "seo_plan.json"
        cover_path = self.output_dir / "cover_plan.json"
        if not seo_path.is_file() or not cover_path.is_file():
            raise FileNotFoundError(self.text["no_data"])
        self.proposals = _read_json(seo_path).get("proposals", [])
        self.candidates = _read_json(cover_path).get("candidates", [])
        if not isinstance(self.proposals, list) or not isinstance(self.candidates, list):
            raise ValueError(self.text["no_data"])

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        intro = QLabel(self.text["intro"])
        intro.setWordWrap(True)
        root.addWidget(intro)

        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, 1)

        cover_page = QWidget(self)
        cover_layout = QVBoxLayout(cover_page)
        cover_layout.addWidget(QLabel(self.text["select_cover"]))
        self.cover_combo = QComboBox(cover_page)
        for candidate in self.candidates:
            if not isinstance(candidate, dict):
                continue
            cover_id = str(candidate.get("cover_id", ""))
            headline = str(candidate.get("headline", ""))
            self.cover_combo.addItem(f"{cover_id} — {headline}", cover_id)
        self.cover_combo.currentIndexChanged.connect(self._show_cover_preview)
        cover_layout.addWidget(self.cover_combo)
        self.cover_preview = QLabel(self.text["missing_preview"], cover_page)
        self.cover_preview.setObjectName("coverPreview")
        self.cover_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_preview.setMinimumSize(480, 270)
        self.cover_preview.setStyleSheet("QLabel#coverPreview { background: #172033; color: #edf2f7; border: 1px solid #cbd5e1; border-radius: 8px; }")
        cover_layout.addWidget(self.cover_preview, 1)
        self.cover_evidence = QLabel(cover_page)
        self.cover_evidence.setWordWrap(True)
        cover_layout.addWidget(self.cover_evidence)
        self.tabs.addTab(cover_page, self.text["cover_tab"])

        seo_page = QWidget(self)
        seo_layout = QVBoxLayout(seo_page)
        hint = QLabel(self.text["seo_hint"], seo_page)
        hint.setWordWrap(True)
        seo_layout.addWidget(hint)
        self.seo_list = QListWidget(seo_page)
        for index, proposal in enumerate(self.proposals, start=1):
            if not isinstance(proposal, dict):
                continue
            kind = str(proposal.get("kind", "proposal"))
            kind_label = self.text.get(f"{kind}_kind", kind)
            evidence = ", ".join(map(str, proposal.get("source_evidence", [])))
            risks = ", ".join(map(str, proposal.get("risk_flags", []))) or "—"
            proposal_id = f"{kind}-{index:02d}"
            item = QListWidgetItem(f"{kind_label}: {proposal.get('text', '')}\n{self.text['evidence']}: {evidence}\n{self.text['risk']}: {risks}")
            item.setData(Qt.ItemDataRole.UserRole, proposal_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.seo_list.addItem(item)
        seo_layout.addWidget(self.seo_list, 1)
        self.tabs.addTab(seo_page, self.text["seo_tab"])

        platform_page = QWidget(self)
        platform_layout = QVBoxLayout(platform_page)
        platform_hint = QLabel(self.text["platform_hint"], platform_page)
        platform_hint.setWordWrap(True)
        platform_layout.addWidget(platform_hint)
        self.platform_checks: dict[str, QCheckBox] = {}
        existing_reviews: dict[str, Any] = {}
        decisions_path = self.output_dir / "platform_reviews.json"
        if decisions_path.is_file():
            try:
                existing_reviews = _read_json(decisions_path).get("platforms", {})
            except (OSError, ValueError, json.JSONDecodeError):
                existing_reviews = {}
        for platform in PLATFORMS:
            package_path = self.output_dir / "publish_packages" / platform / "publish_package.json"
            if not package_path.is_file():
                continue
            try:
                package = _read_json(package_path)
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            video = package.get("recommended_video")
            video_exists = bool(video and (self.output_dir / video).is_file())
            status = "" if video_exists else f" — {self.text['original_video_missing']}"
            previous = existing_reviews.get(platform, {}) if isinstance(existing_reviews, dict) else {}
            if not isinstance(previous, dict):
                previous = {}
            stale = bool(previous.get("user_approved"))
            if previous.get("review_fingerprint") and previous.get("user_approved"):
                try:
                    stale = previous["review_fingerprint"] != platform_review_fingerprint(
                        self.output_dir, platform, previous.get("recommended_video")
                    )
                except (OSError, ValueError):
                    stale = True
            if stale:
                status += self.text["stale"]
            checkbox = QCheckBox(f"{package.get('label', platform)}{status}", platform_page)
            checkbox.setChecked(bool(previous.get("user_approved")) and not stale)
            self.platform_checks[platform] = checkbox
            platform_layout.addWidget(checkbox)
        if not self.platform_checks:
            empty = QLabel(self.text["missing_platform"], platform_page)
            empty.setWordWrap(True)
            platform_layout.addWidget(empty)
        platform_layout.addStretch(1)
        self.tabs.addTab(platform_page, self.text["platform_tab"])

        buttons = QHBoxLayout()
        self.save_button = QPushButton(self.text["save"], self)
        self.save_button.setObjectName("saveReviewButton")
        self.save_button.clicked.connect(self._save)
        close_button = QPushButton(self.text["close"], self)
        close_button.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(self.save_button)
        buttons.addWidget(close_button)
        root.addLayout(buttons)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.language == "ar" else Qt.LayoutDirection.LeftToRight)
        self._show_cover_preview()

    def _candidate(self) -> dict[str, Any] | None:
        cover_id = self.cover_combo.currentData()
        return next((row for row in self.candidates if isinstance(row, dict) and row.get("cover_id") == cover_id), None)

    def _show_cover_preview(self, *_args) -> None:
        candidate = self._candidate()
        if candidate is None:
            self.cover_preview.setPixmap(QPixmap())
            self.cover_preview.setText(self.text["missing_preview"])
            self.cover_evidence.setText("")
            return
        draft = Path(str(candidate.get("draft_path", "")))
        if not draft.is_absolute():
            draft = self.output_dir / draft
        try:
            resolved = draft.resolve()
            safe = resolved.is_relative_to(self.output_dir)
        except (OSError, RuntimeError):
            safe = False
        pixmap = QPixmap(str(resolved)) if safe and resolved.is_file() else QPixmap()
        if pixmap.isNull():
            self.cover_preview.setPixmap(QPixmap())
            self.cover_preview.setText(self.text["missing_preview"])
        else:
            self.cover_preview.setText("")
            self.cover_preview.setPixmap(pixmap.scaled(
                self.cover_preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
        self.cover_evidence.setText(
            f"{self.text['evidence']}: {', '.join(map(str, candidate.get('evidence_refs', [])))}"
        )

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().resizeEvent(event)
        if hasattr(self, "cover_combo"):
            self._show_cover_preview()

    def _checked_proposal_ids(self) -> list[str]:
        return [
            str(self.seo_list.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(self.seo_list.count())
            if self.seo_list.item(index).checkState() == Qt.CheckState.Checked
        ]

    def _save(self) -> None:
        selected = self._checked_proposal_ids()
        if not any(item.startswith("title-") for item in selected):
            QMessageBox.warning(self, self.text["title"], self.text["missing_title"])
            return
        cover_id = self.cover_combo.currentData()
        if not cover_id or self._candidate() is None:
            QMessageBox.warning(self, self.text["title"], self.text["missing_cover"])
            return
        platforms = [name for name, checkbox in self.platform_checks.items() if checkbox.isChecked()]
        if not platforms:
            QMessageBox.warning(self, self.text["title"], self.text["missing_platform"])
            return
        try:
            approvals = {
                platform: build_platform_approval(
                    self.output_dir,
                    platform,
                    approved_proposal_ids=selected,
                    selected_cover_id=str(cover_id),
                    user_confirmed=True,
                )
                for platform in platforms
            }
            path = save_platform_approvals(self.output_dir, approvals)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, self.text["title"], self.text["save_error"].format(error=exc))
            return
        QMessageBox.information(self, self.text["title"], self.text["saved"].format(path=path))
        self.accept()
