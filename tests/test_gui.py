import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QThread, Qt
from PySide6.QtWidgets import QApplication

from app.gui import FirstRunSetupDialog, LocalModelManagerWorker, MainWindow, configure_bundled_ffmpeg


def test_bundled_ffmpeg_folder_is_added_to_path(tmp_path, monkeypatch):
    bundled_bin = tmp_path / "ffmpeg" / "bin"
    bundled_bin.mkdir(parents=True)
    monkeypatch.setenv("PATH", "original-path")

    assert configure_bundled_ffmpeg(tmp_path) == bundled_bin
    assert str(bundled_bin) in os.environ["PATH"].split(os.pathsep)


def test_gui_starts_in_arabic_and_switches_language():
    settings = QSettings("AutoCutAI", "AutoCutAIStudio")
    old_language = settings.value("language")
    settings.setValue("language", "ar")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.language == "ar"
    assert window.layoutDirection() == Qt.LayoutDirection.RightToLeft
    assert window.run_button.text() == "ابدأ المعالجة"
    assert window.vision_model_edit.text() == "qwen3-vl:4b"
    assert window.vision_url_edit.text() == "http://127.0.0.1:11434"
    assert window.vision_url_edit.isReadOnly()
    window.show()
    app.processEvents()
    assert not window.isHidden()

    window._toggle_language()
    assert window.language == "en"
    assert window.layoutDirection() == Qt.LayoutDirection.LeftToRight
    assert window.run_button.text() == "Start processing"
    window.close()
    app.processEvents()
    if old_language is None:
        settings.remove("language")
    else:
        settings.setValue("language", old_language)


def test_gui_exposes_caption_and_dubbing_language_choices():
    settings = QSettings("AutoCutAI", "AutoCutAIStudio")
    old_language = settings.value("language")
    old_caption = settings.value("caption_language")
    old_dub = settings.value("dub_language")
    settings.setValue("language", "ar")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert [window.caption_combo.itemData(i) for i in range(window.caption_combo.count())] == [
        "source", "ar", "en", "bilingual"
    ]
    assert [window.dub_combo.itemData(i) for i in range(window.dub_combo.count())] == [
        "none", "ar", "en"
    ]
    window.caption_combo.setCurrentIndex(1)
    assert window.transcribe_check.isChecked()
    assert window.caption_combo.currentText() == "ترجمة عربية"
    window.close()
    app.processEvents()
    if old_language is None:
        settings.remove("language")
    else:
        settings.setValue("language", old_language)
    if old_caption is None:
        settings.remove("caption_language")
    else:
        settings.setValue("caption_language", old_caption)
    if old_dub is None:
        settings.remove("dub_language")
    else:
        settings.setValue("dub_language", old_dub)


def test_gui_exposes_audio_censor_sounds_and_enables_transcription():
    settings = QSettings("AutoCutAI", "AutoCutAIStudio")
    old_sound = settings.value("censor_sound")
    old_words = settings.value("censor_words")
    settings.setValue("censor_sound", "none")
    settings.remove("censor_words")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert [window.censor_combo.itemData(i) for i in range(window.censor_combo.count())] == [
        "none", "duck", "beep", "mute"
    ]
    assert not window.censor_words_edit.isEnabled()
    assert "يا كلب" in window.censor_words_edit.text()
    window.censor_combo.setCurrentIndex(1)
    assert window.transcribe_check.isChecked()
    assert window.censor_words_edit.isEnabled()
    window.close()
    app.processEvents()
    if old_sound is None:
        settings.remove("censor_sound")
    else:
        settings.setValue("censor_sound", old_sound)
    if old_words is None:
        settings.remove("censor_words")
    else:
        settings.setValue("censor_words", old_words)


def test_first_run_setup_runs_off_gui_thread_and_reports_progress(monkeypatch):
    app = QApplication.instance() or QApplication([])
    calls = []

    def fake_setup(report):
        calls.append(QThread.currentThread() != app.thread())
        if len(calls) == 1:
            report("deepseek", "pulling model", 25, 100)
            report("whisper", "Downloading model.bin", 512 * 1024**2, 2 * 1024**3)
            raise RuntimeError("simulated retryable failure")
        report("verification", "complete", 100, 100)

    monkeypatch.setattr("app.gui.run_first_run_setup", fake_setup)
    dialog = FirstRunSetupDialog("en")
    dialog.show()

    deadline = 5.0
    import time
    started = time.monotonic()
    while dialog.thread is not None and time.monotonic() - started < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()

    assert calls == [True]
    assert dialog.stage_rows["deepseek"][1].value() == 25
    whisper_state = dialog.stage_rows["whisper"][0].text()
    assert dialog.stage_rows["whisper"][1].value() == 25
    assert "512.0 MiB of 2.0 GiB downloaded" in whisper_state
    assert "1.5 GiB remaining" in whisper_state
    assert "simulated retryable failure" in dialog.error_label.text()
    assert dialog.retry_button.isVisible()

    dialog.retry_button.click()
    started = time.monotonic()
    while dialog.thread is not None and time.monotonic() - started < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()

    assert calls == [True, True]
    assert dialog.result() == dialog.DialogCode.Accepted
    dialog.close()


def test_model_manager_checks_registry_and_exact_disk_requirement_before_pull(monkeypatch, tmp_path):
    from engine import first_run

    events = []

    class Client:
        def pull_model(self, model, _report):
            events.append(("pull", model))

    monkeypatch.setattr("app.gui.OllamaLocalClient", Client)
    monkeypatch.setattr(first_run, "ollama_models_dir", lambda: tmp_path / "ollama" / "models")
    monkeypatch.setattr(first_run, "_verified_ollama_blobs", lambda _path, _layers: {})

    def manifest(model):
        events.append(("manifest", model))
        return [("a" * 64, 123456)]

    def check(requirements):
        events.append(("space", requirements[0].bytes_required))

    monkeypatch.setattr(first_run, "ollama_manifest_layers", manifest)
    monkeypatch.setattr(first_run, "check_disk_space", check)
    worker = LocalModelManagerWorker("pull", "qwen3-vl:4b")
    worker.run()

    assert events == [
        ("manifest", "qwen3-vl:4b"),
        ("space", 123456),
        ("pull", "qwen3-vl:4b"),
    ]


def test_gui_exposes_visual_styles_and_allowlisted_effects():
    settings = QSettings("AutoCutAI", "AutoCutAIStudio")
    old_style = settings.value("visual_style")
    old_effect = settings.value("visual_effect")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert [window.visual_style_combo.itemData(i) for i in range(window.visual_style_combo.count())] == [
        "default", "high_contrast", "cinematic"
    ]
    assert [window.visual_effect_combo.itemData(i) for i in range(window.visual_effect_combo.count())] == [
        "none", "fade", "soft_grade"
    ]
    window.visual_style_combo.setCurrentIndex(1)
    window.visual_effect_combo.setCurrentIndex(1)
    window._save_settings()
    assert settings.value("visual_style") == "high_contrast"
    assert settings.value("visual_effect") == "fade"
    window.close()
    app.processEvents()
    if old_style is None:
        settings.remove("visual_style")
    else:
        settings.setValue("visual_style", old_style)
    if old_effect is None:
        settings.remove("visual_effect")
    else:
        settings.setValue("visual_effect", old_effect)
