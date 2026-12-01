from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from engine.first_run import (
    canonical_model_name,
    has_whisper_weights,
    log_dir,
    user_data_dir,
    whisper_model_path,
)
from engine.local_models import LOCAL_MODEL_CATALOG, OllamaLocalClient
from engine.repair import repair_whisper_only


LABELS = {
    "ar": {
        "title": "مركز الصيانة والإصلاح",
        "intro": "افحص حالة التطبيق والمكونات المحلية. الإصلاح يستهدف Whisper أو نموذجًا واحدًا فقط؛ لا تُحذف المشاريع أو الفيديوهات أو النماذج الأخرى.",
        "diagnose": "فحص صحة التطبيق",
        "repair": "الصيانة والإصلاح",
        "update": "تحديث التطبيق",
        "component": "المكوّن المراد إصلاحه",
        "copy": "نسخ تقرير التشخيص",
        "logs": "فتح سجل الأخطاء",
        "close": "إغلاق",
        "checking": "جارٍ فحص المكونات المحلية…",
        "repairing": "جارٍ الإصلاح…",
        "repair_confirm": "سيتم إصلاح {component} وحده دون حذف مشاريعك أو تعديل المكونات الأخرى. قد يحتاج Whisper إلى تنزيل عدة GB. هل تريد المتابعة؟",
        "update_note": "سيفتح هذا زر التحديث صفحة الإصدارات الرسمية للتنزيل اليدوي. لا يوجد في هذا البناء محدث تلقائي مع rollback؛ لن تتغير ملفات التطبيق من هذه الشاشة.",
        "copied": "نُسخ تقرير التشخيص إلى الحافظة.",
        "no_logs": "مجلد السجلات غير موجود بعد.",
        "repair_done": "انتهت العملية: {result}",
        "error": "تعذر إكمال العملية: {error}",
        "model_unavailable": "لا يمكن إصلاح النموذج قبل تشغيل Ollama محليًا.",
        "no_component": "لا يوجد مكوّن قابل للإصلاح.",
    },
    "en": {
        "title": "Maintenance & Repair Center",
        "intro": "Inspect the application and local components. Repair targets Whisper or one model only; projects, videos, and other models are not deleted.",
        "diagnose": "Check application health",
        "repair": "Maintenance & Repair",
        "update": "Update application",
        "component": "Component to repair",
        "copy": "Copy diagnostic report",
        "logs": "Open error logs",
        "close": "Close",
        "checking": "Checking local components…",
        "repairing": "Repair in progress…",
        "repair_confirm": "Only {component} will be repaired. Projects and other components will not be deleted or changed. Whisper may require several GB of downloads. Continue?",
        "update_note": "This update button opens the official releases page for manual download. This build does not have a self-updater with rollback; application files will not be changed from this screen.",
        "copied": "Diagnostic report copied to clipboard.",
        "no_logs": "The log folder does not exist yet.",
        "repair_done": "Operation finished: {result}",
        "error": "The operation could not be completed: {error}",
        "model_unavailable": "Start local Ollama before repairing an Ollama model.",
        "no_component": "No repairable component is available.",
    },
}

RELEASES_URL = "https://github.com/jamspound/jamrig/releases/latest"


class MaintenanceWorker(QObject):
    progress = Signal(str, object, object)
    succeeded = Signal(str)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, component: str):
        super().__init__()
        self.component = component

    @Slot()
    def run(self) -> None:
        try:
            if self.component == "whisper":
                result = repair_whisper_only(
                    progress=lambda message, done, total: self.progress.emit(message, done, total),
                )
                self.succeeded.emit(f"{result.status}: {result.message}")
                return
            client = OllamaLocalClient(timeout=3.0)
            if not client.is_available():
                raise RuntimeError("Ollama local API is unavailable")
            self.progress.emit(f"Pulling only {self.component}", 0, None)
            client.pull_model(
                self.component,
                lambda status, done, total: self.progress.emit(status, done, total),
            )
            names = {canonical_model_name(str(item.get("name", item.get("model", "")))) for item in client.list_models()}
            if canonical_model_name(self.component) not in names:
                raise RuntimeError(f"Ollama did not list {self.component} after repair")
            self.succeeded.emit(f"{self.component} is installed and listed by the local Ollama API")
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            self.finished.emit()


class MaintenanceDialog(QDialog):
    def __init__(self, language: str = "ar", parent=None):
        super().__init__(parent)
        self.language = language if language in LABELS else "en"
        self.text = LABELS[self.language]
        self.thread: QThread | None = None
        self.worker: MaintenanceWorker | None = None
        self.diagnostic_report: dict = {}
        self.setWindowTitle(self.text["title"])
        self.setMinimumSize(680, 560)
        self._build_ui()
        self._diagnose()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        intro = QLabel(self.text["intro"], self)
        intro.setWordWrap(True)
        root.addWidget(intro)

        self.status_label = QLabel(self.text["checking"], self)
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)
        self.report_view = QTextEdit(self)
        self.report_view.setReadOnly(True)
        self.report_view.setMinimumHeight(250)
        root.addWidget(self.report_view, 1)

        form = QHBoxLayout()
        self.component_combo = QComboBox(self)
        self.component_combo.setObjectName("repairComponentCombo")
        self.component_combo.addItem("Whisper", "whisper")
        for spec in LOCAL_MODEL_CATALOG:
            self.component_combo.addItem(spec.display_name, spec.name)
        form.addWidget(QLabel(self.text["component"], self))
        form.addWidget(self.component_combo, 1)
        root.addLayout(form)

        actions = QHBoxLayout()
        self.diagnose_button = QPushButton(self.text["diagnose"], self)
        self.diagnose_button.setObjectName("diagnose_button")
        self.diagnose_button.clicked.connect(self._diagnose)
        self.repair_button = QPushButton(self.text["repair"], self)
        self.repair_button.setObjectName("maintenance_repair_button")
        self.repair_button.clicked.connect(self._repair_selected)
        self.update_button = QPushButton(self.text["update"], self)
        self.update_button.setObjectName("update_application_button")
        self.update_button.clicked.connect(self._open_update_page)
        actions.addWidget(self.diagnose_button)
        actions.addWidget(self.repair_button)
        actions.addWidget(self.update_button)
        root.addLayout(actions)

        footer = QHBoxLayout()
        self.copy_button = QPushButton(self.text["copy"], self)
        self.copy_button.clicked.connect(self._copy_report)
        self.logs_button = QPushButton(self.text["logs"], self)
        self.logs_button.clicked.connect(self._open_logs)
        self.close_button = QPushButton(self.text["close"], self)
        self.close_button.clicked.connect(self.accept)
        footer.addWidget(self.copy_button)
        footer.addWidget(self.logs_button)
        footer.addStretch(1)
        footer.addWidget(self.close_button)
        root.addLayout(footer)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.language == "ar" else Qt.LayoutDirection.LeftToRight)

    def _diagnose(self) -> None:
        from engine.first_run import format_bytes

        rows: list[dict[str, str]] = []
        for name in ("ffmpeg", "ffprobe"):
            executable = shutil.which(name)
            rows.append({"component": name, "status": "healthy" if executable else "missing", "detail": executable or "not found on PATH"})
        rows.append({"component": "PySide6", "status": "healthy" if importlib.util.find_spec("PySide6") else "missing", "detail": sys.version.split()[0]})
        whisper_ok = has_whisper_weights(whisper_model_path())
        rows.append({"component": "Whisper weights", "status": "healthy" if whisper_ok else "repairable", "detail": str(whisper_model_path())})
        try:
            from PIL import ImageFont
            from engine.styles import resolve_font
            font_path, warning = resolve_font("Noto Sans Arabic")
            raqm = bool(getattr(getattr(ImageFont, "core", None), "HAVE_RAQM", False))
            detail = f"{font_path or 'fallback font'}; RAQM={'yes' if raqm else 'no'}"
            rows.append({"component": "Arabic font/rendering", "status": "healthy" if font_path and raqm and not warning else "warning", "detail": detail})
        except Exception as exc:
            rows.append({"component": "Arabic font/rendering", "status": "warning", "detail": str(exc)})
        try:
            client = OllamaLocalClient(timeout=2.0)
            if not client.is_available():
                raise RuntimeError("local API unavailable")
            installed = {canonical_model_name(str(item.get("name", item.get("model", "")))) for item in client.list_models()}
            rows.append({"component": "Ollama service", "status": "healthy", "detail": "http://127.0.0.1:11434"})
            for spec in LOCAL_MODEL_CATALOG:
                present = canonical_model_name(spec.name) in installed
                rows.append({"component": spec.display_name, "status": "healthy" if present else "repairable", "detail": spec.name if present else "not installed; can repair this model individually"})
        except Exception as exc:
            rows.append({"component": "Ollama service", "status": "missing", "detail": str(exc)})
            for spec in LOCAL_MODEL_CATALOG:
                rows.append({"component": spec.display_name, "status": "unavailable", "detail": "start local Ollama before checking models"})
        try:
            usage = shutil.disk_usage(user_data_dir().expanduser())
            rows.append({"component": "Disk space", "status": "healthy", "detail": f"{format_bytes(usage.free)} free at {user_data_dir()}"})
        except OSError as exc:
            rows.append({"component": "Disk space", "status": "warning", "detail": str(exc)})
        report = {"schema_version": 1, "application": "JAMRIG", "python": sys.version, "frozen": bool(getattr(sys, "frozen", False)), "components": rows}
        self.diagnostic_report = report
        self.report_view.setPlainText(json.dumps(report, ensure_ascii=False, indent=2))
        bad = sum(row["status"] not in {"healthy", "warning"} for row in rows)
        self.status_label.setText(f"{self.text['diagnose']}: {len(rows)} components checked; {bad} missing or repairable.")

    def _repair_selected(self) -> None:
        if self.thread is not None and self.thread.isRunning():
            return
        component = str(self.component_combo.currentData() or "")
        if not component:
            QMessageBox.warning(self, self.text["title"], self.text["no_component"])
            return
        answer = QMessageBox.question(
            self,
            self.text["repair"],
            self.text["repair_confirm"].format(component=component),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.status_label.setText(self.text["repairing"])
        self._set_busy(True)
        self.thread = QThread(self)
        self.worker = MaintenanceWorker(component)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_progress)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self._on_worker_finished)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    @Slot(str, object, object)
    def _on_progress(self, message: str, completed, total) -> None:
        if completed is not None and total:
            try:
                percent = max(0, min(100, int(int(completed) * 100 / int(total))))
                self.status_label.setText(f"{message} — {percent}%")
                return
            except (TypeError, ValueError, ZeroDivisionError):
                pass
        self.status_label.setText(str(message))

    @Slot(str)
    def _on_success(self, result: str) -> None:
        self.status_label.setText(self.text["repair_done"].format(result=result))
        self.report_view.append("\n" + result)

    @Slot(str)
    def _on_failure(self, error: str) -> None:
        self.status_label.setText(self.text["error"].format(error=error))
        self.report_view.append("\n" + error)

    @Slot()
    def _on_worker_finished(self) -> None:
        self.thread = None
        self.worker = None
        self._set_busy(False)
        self._diagnose()

    def _set_busy(self, busy: bool) -> None:
        for button in (self.diagnose_button, self.repair_button, self.update_button, self.copy_button, self.logs_button):
            button.setEnabled(not busy)
        self.component_combo.setEnabled(not busy)
        self.close_button.setEnabled(not busy)

    def _open_update_page(self) -> None:
        answer = QMessageBox.information(
            self, self.text["update"], self.text["update_note"],
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Ok,
        )
        if answer == QMessageBox.StandardButton.Ok:
            QDesktopServices.openUrl(QUrl(RELEASES_URL))

    def _copy_report(self) -> None:
        QApplication.clipboard().setText(json.dumps(self.diagnostic_report, ensure_ascii=False, indent=2))
        self.status_label.setText(self.text["copied"])

    def _open_logs(self) -> None:
        directory = log_dir()
        if not directory.is_dir():
            QMessageBox.information(self, self.text["title"], self.text["no_logs"])
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory.resolve())))

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        if self.thread is not None and self.thread.isRunning():
            event.ignore()
            return
        event.accept()
