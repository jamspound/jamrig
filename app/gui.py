from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QThread, QTimer, Signal, Slot, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from engine.audio_censor import DEFAULT_CENSOR_TERMS
from engine.first_run import run_first_run_setup, setup_is_ready
from engine.local_models import LOCAL_MODEL_CATALOG, OllamaLocalClient
from engine.pipeline import process_video
from engine.translation import DEFAULT_TRANSLATION_MODEL
from engine.dubbing import available_voice


TEXT = {
    "ar": {
        "window_title": "jamrig — استوديو تحرير الفيديو",
        "headline": "حوّل الفيديو الخام إلى مخرجات جاهزة للنشر",
        "subtitle": "الاستدلال محلي عبر Ollama على هذا الجهاز. تنزيل النماذج اختياري ويحتاج إنترنت ومساحة تخزين.",
        "language": "English",
        "models": "إدارة نماذج AI المحلية",
        "maintenance": "الصيانة والإصلاح",
        "review_cover_seo": "مراجعة الغلاف وSEO",
        "models_title": "نماذج الذكاء الاصطناعي المحلية",
        "models_intro": "لكل نموذج دور: DeepSeek R1 للتخطيط، وQwen3-VL لفهم المشاهد، وQwen2.5 3B للترجمة. لا تُضمّن النماذج مع المثبّت ولا تُنزّل تلقائيًا؛ نزّل كل نموذج بعد موافقتك. تعمل محليًا، وشغّلها بالتتابع لتقليل ضغط الذاكرة.",
        "models_refresh": "تحديث قائمة النماذج",
        "models_open_ollama": "تنزيل Ollama",
        "models_close": "إغلاق",
        "models_checking": "جارٍ الاتصال بـ Ollama المحلي…",
        "models_unavailable": "Ollama غير متاح على هذا الجهاز. ثبّته وشغّله ثم حدّث القائمة.",
        "models_connected": "Ollama متصل محليًا. النماذج المثبّتة: {names}",
        "models_none": "لا توجد نماذج محلية مثبّتة بعد.",
        "models_pull": "تنزيل النموذج",
        "models_installed": "مثبّت محليًا",
        "models_download_confirm": "سيُنزل {model} (الحجم التقريبي {size} GB) من الإنترنت إلى هذا الجهاز. قد يختلف الحجم الفعلي. هل تريد المتابعة؟",
        "models_progress": "{status} — {percent}%",
        "models_done": "اكتمل تنزيل {model}.",
        "models_error": "تعذر تنزيل/فحص النماذج: {error}",
        "models_role_text": "للتخطيط النصي المحلي",
        "models_role_vision": "لفهم إطارات المشاهد محليًا",
        "models_role_translation": "للترجمة المحلية إلى العربية والإنجليزية",
        "models_specs_note": "النماذج اختيارية وتُنزل بعد موافقتك. على بطاقة 8 GB لا تُشغّل نماذج كبيرة معًا؛ تُفرّغ الذاكرة بين المراحل.",
        "models_space_low": "المساحة غير كافية: {error}",
        "models_space_note": "الحجم المعروض تقريبي فقط؛ قبل التنزيل يفحص JAMRIG manifest الرسمي وحجم الملفات والمساحة على وجهة OLLAMA_MODELS الفعلية.",
        "models_space_error": "تعذر فحص المساحة قبل التنزيل: {error}",
        "input_group": "ملفات ومجلد الإخراج",
        "input": "ملف الفيديو",
        "output": "مجلد النتائج",
        "browse_file": "اختيار فيديو…",
        "browse_folder": "اختيار مجلد…",
        "settings_group": "إعدادات المعالجة",
        "platforms": "منصات الإخراج",
        "resolution": "الدقة",
        "visual_style": "نمط المخرجات القصيرة",
        "style_default": "افتراضي",
        "style_high_contrast": "تباين عالٍ",
        "style_cinematic": "سينمائي",
        "visual_effect": "مؤثر بصري للمقاطع القصيرة",
        "effect_none": "بدون مؤثر",
        "effect_fade": "تلاشي دخول/خروج",
        "effect_soft_grade": "معالجة لونية خفيفة",
        "extras_group": "خيارات اختيارية",
        "transcribe": "تفريغ الكلام وترجمته على الشاشة بلغة المتحدث (تلقائي: عربي/إنجليزي/مختلط)",
        "caption_language": "لغة النص الظاهر",
        "caption_source": "كما نُطق (تلقائي)",
        "caption_ar": "ترجمة عربية",
        "caption_en": "ترجمة إنجليزية",
        "caption_bilingual": "الأصل + الترجمة للغة الأخرى",
        "dub_language": "الصوت المدبلج",
        "dub_none": "بدون دبلجة صوتية",
        "dub_ar": "دبلجة عربية",
        "dub_en": "دبلجة إنجليزية",
        "censor_sound": "مؤثر تغطية الشتائم",
        "censor_none": "بدون رقابة",
        "censor_duck": "نغمة بطة",
        "censor_beep": "صفارة",
        "censor_mute": "كتم الصوت",
        "censor_words": "كلمات وعبارات محجوبة",
        "censor_hint": "يستخدم توقيت الكلمات من Whisper؛ القائمة الافتراضية تتضمن «فك / fuck» و«يا كلب» وبعض الألفاظ الشائعة. أضف كلمات مفصولة بفواصل. المؤثر يطبق على المخرجات فقط، وFull Original لا يتغير. راجع النتيجة لاحتمال خطأ التفريغ.",
        "translation_model_missing": "تحتاج الترجمة إلى Ollama ونموذج محلي {model} (نحو {size} GB). افتح إدارة النماذج لتنزيله؟",
        "translation_ollama_missing": "الترجمة تعمل محليًا وتتطلب تثبيت Ollama وتشغيله. هل تريد فتح إدارة النماذج؟",
        "voice_missing": "لا يوجد صوت نطق {language} مثبت في Windows. أضف صوت اللغة من إعدادات Windows ثم أعد تشغيل jamrig.",
        "translation_hint": "اختر لغة النص أو دبلجة الصوت بشكل مستقل. الترجمة محلية عبر Ollama؛ الدبلجة تستخدم أصوات Windows المثبتة.",
        "transcribe_download_confirm": "إذا لم تكن أوزان Whisper مخزنة محليًا فسيتم تنزيلها من الإنترنت عند أول استخدام. التفريغ نفسه يعمل على هذا الجهاز. هل تريد المتابعة؟",
        "scenes": "تحليل المشاهد وإنشاء مقاطع ترويجية قصيرة",
        "director": "إنشاء خطة مخرج محلية استشارية (DeepSeek؛ لا تطبّق قصّات القصة تلقائيًا)",
        "director_hint": "ينشئ Hook وPromo وStory بنطاقات مستقلة، ويحفظ الأصل كاملًا دون قص. يحتاج تفريغًا أو تحليل مشاهد ونموذج deepseek-r1:8b. راجع director_plan.json وfour_output_plan.json.",
        "logo_enable": "إضافة الشعار للمقاطع القصيرة",
        "logo_choose": "اختيار صورة الشعار…",
        "jingle_enable": "إضافة نغمة بداية للمقاطع القصيرة",
        "jingle_choose": "اختيار ملف النغمة…",
        "branding_hint": "اختر ملفًا بنفسك ثم فعّل مربعه. الأصل الكامل يبقى كما هو بلا شعار أو صوت إضافي.",
        "shorts_count": "عدد المقاطع",
        "vision_url": "عنوان Ollama المحلي",
        "vision_model": "اسم نموذج الرؤية",
        "run": "ابدأ المعالجة",
        "checking": "فحص الأدوات",
        "open_folder": "فتح مجلد النتائج",
        "review_empty": "شغّل المعالجة أولًا لإنشاء مقترحات الغلاف وSEO.",
        "ready": "جاهز — اختر فيديو ومجلد إخراج.",
        "beta_note": "المخرج يبني ثلاث مقاطع قصيرة مستقلة ويحتفظ بالأصل الكامل. راجع النصوص والكلمات المقترحة قبل النشر؛ لا توجد ضمانات لترتيب Google.",
        "tool_missing": "يلزم تثبيت FFmpeg وFFprobe وإضافتهما إلى PATH قبل المعالجة. بعد تثبيتهما أعد تشغيل التطبيق.",
        "input_missing": "اختر ملف فيديو موجودًا.",
        "output_missing": "اختر مجلد إخراج.",
        "branding_missing": "اختر ملف الشعار أو النغمة المفعّلة، أو أوقف خيار الإضافة.",
        "platform_missing": "اختر منصة إخراج واحدة على الأقل.",
        "whisper_missing": "محرك faster-whisper غير موجود في هذا البناء. استخدم بناء Windows الافتراضي أو ثبّت الإضافة الاختيارية من مصدر المشروع.",
        "working": "تجري المعالجة… قد تستغرق وقتًا بحسب مدة الفيديو والدقة.",
        "done": "اكتملت المعالجة.",
        "done_warn": "اكتملت المعالجة مع تحذيرات؛ راجع السجل وprocessing_report.json.",
        "failed": "تعذرت المعالجة",
        "select_video": "اختيار فيديو",
        "select_output": "اختيار مجلد النتائج",
        "log_title": "الحالة والسجل",
        "vision_hint": "يتطلب تحليل الرؤية تشغيل Ollama وتنزيل qwen3-vl:4b من إدارة النماذج. عند غياب النموذج سيُعلّم النظام التحليل بأنه fallback.",
        "youtube": "YouTube أفقي",
        "tiktok": "TikTok رأسي",
        "facebook": "Facebook أفقي",
        "instagram": "Instagram Reels رأسي",
        "done_details": "النتائج محفوظة في:\n{path}",
        "doctor_ok": "تم العثور على FFmpeg وFFprobe. يمكنك بدء المعالجة.",
        "doctor_fail": "لم يتم العثور على: {missing}. ثبّتهما وأضفهما إلى PATH.",
        "overwrite_confirm": "توجد {count} ملفات سابقة بهذا الاسم في مجلد الإخراج. سيستبدلها FFmpeg. هل تريد المتابعة؟",
    },
    "en": {
        "window_title": "jamrig — AI Video Studio",
        "headline": "Turn raw video into platform-ready exports",
        "subtitle": "Inference runs locally through Ollama on this PC. Model downloads are optional and require Internet and disk space.",
        "language": "العربية",
        "models": "Manage local AI models",
        "maintenance": "Maintenance & Repair",
        "review_cover_seo": "Review cover & SEO",
        "models_title": "Local AI models",
        "models_intro": "Each model has a separate role: DeepSeek R1 plans edits, Qwen3-VL analyzes scenes, and Qwen2.5 3B translates. They are not bundled or downloaded automatically; approve each download yourself. Inference is local. Run models sequentially to reduce memory pressure.",
        "models_refresh": "Refresh model list",
        "models_open_ollama": "Get Ollama",
        "models_close": "Close",
        "models_checking": "Checking local Ollama…",
        "models_unavailable": "Ollama is not available on this PC. Install and start it, then refresh.",
        "models_connected": "Ollama is connected locally. Installed models: {names}",
        "models_none": "No local models are installed yet.",
        "models_pull": "Download model",
        "models_installed": "Installed locally",
        "models_download_confirm": "This downloads {model} (approximately {size} GB) from the Internet to this PC. Actual size may vary. Continue?",
        "models_progress": "{status} — {percent}%",
        "models_done": "Downloaded {model}.",
        "models_error": "Could not inspect/download models: {error}",
        "models_role_text": "For local text planning",
        "models_role_vision": "For local scene-frame analysis",
        "models_role_translation": "For local Arabic/English translation",
        "models_specs_note": "Models are optional and download only after confirmation. On an 8 GB GPU, avoid running large models together; memory is released between stages.",
        "models_space_low": "Insufficient free space: {error}",
        "models_space_note": "The displayed size is approximate; before pulling, JAMRIG checks the official registry manifest and free space on the actual OLLAMA_MODELS destination.",
        "models_space_error": "Could not preflight free space before download: {error}",
        "input_group": "Video and output folder",
        "input": "Video file",
        "output": "Output folder",
        "browse_file": "Choose video…",
        "browse_folder": "Choose folder…",
        "settings_group": "Processing settings",
        "platforms": "Export platforms",
        "resolution": "Resolution",
        "visual_style": "Short-edit style",
        "style_default": "Default",
        "style_high_contrast": "High contrast",
        "style_cinematic": "Cinematic",
        "visual_effect": "Short-edit visual effect",
        "effect_none": "No effect",
        "effect_fade": "Fade in/out",
        "effect_soft_grade": "Soft color grade",
        "extras_group": "Optional features",
        "transcribe": "Transcribe and caption in the detected spoken language (Arabic/English/mixed)",
        "caption_language": "On-screen caption language",
        "caption_source": "As spoken (automatic)",
        "caption_ar": "Arabic translation",
        "caption_en": "English translation",
        "caption_bilingual": "Original + translation into the other language",
        "dub_language": "Translated voice audio",
        "dub_none": "No voice dubbing",
        "dub_ar": "Arabic voice-over",
        "dub_en": "English voice-over",
        "censor_sound": "Profanity-cover sound",
        "censor_none": "No censoring",
        "censor_duck": "Duck quack",
        "censor_beep": "Beep",
        "censor_mute": "Mute",
        "censor_words": "Words and phrases to censor",
        "censor_hint": "Uses Whisper word timings. Defaults include “فك / fuck”, “يا كلب”, and common profanity. Add comma-separated terms. The effect applies to edited outputs only; Full Original remains unchanged. Review for transcription mistakes.",
        "translation_model_missing": "Translation needs Ollama and the local {model} model (about {size} GB). Open Model Manager to download it?",
        "translation_ollama_missing": "Local translation requires Ollama to be installed and running. Open Model Manager?",
        "voice_missing": "No installed Windows {language} speech voice was found. Add a speech voice in Windows Settings, then restart jamrig.",
        "translation_hint": "Choose on-screen text and translated speech independently. Translation uses local Ollama; dubbing uses installed Windows speech voices.",
        "transcribe_download_confirm": "If Whisper weights are not cached locally, they will download from the Internet on first use. Transcription itself runs on this PC. Continue?",
        "scenes": "Analyze scenes and render short promotional clips",
        "director": "Generate an advisory local Director plan (DeepSeek; story cuts are not auto-applied)",
        "director_hint": "Creates independent Hook, Promo and Story edits and preserves the full source unchanged. Requires transcription or scene analysis and deepseek-r1:8b. Review director_plan.json and four_output_plan.json.",
        "logo_enable": "Add logo to short edits",
        "logo_choose": "Choose logo image…",
        "jingle_enable": "Add an opening jingle to short edits",
        "jingle_choose": "Choose jingle audio…",
        "branding_hint": "Choose a file, then enable its checkbox. Full Original remains untouched, with no added logo or audio.",
        "shorts_count": "Clip count",
        "vision_url": "Local Ollama URL",
        "vision_model": "Vision model name",
        "run": "Start processing",
        "checking": "Check tools",
        "open_folder": "Open output folder",
        "review_empty": "Run processing first to create cover and SEO proposals.",
        "ready": "Ready — choose a video and output folder.",
        "beta_note": "Director builds three independent short edits and preserves the full source. Review suggested wording and keywords before publishing; ranking is not guaranteed.",
        "tool_missing": "FFmpeg and FFprobe must be installed and available on PATH. Restart the app after installing them.",
        "input_missing": "Choose an existing video file.",
        "output_missing": "Choose an output folder.",
        "branding_missing": "Choose the enabled logo/jingle file, or turn that option off.",
        "platform_missing": "Select at least one output platform.",
        "whisper_missing": "The faster-whisper engine is not present in this build. Use the default Windows build or install the optional extra from the source checkout.",
        "working": "Processing… This may take a while depending on video length and resolution.",
        "done": "Processing completed.",
        "done_warn": "Processing completed with warnings; review the log and processing_report.json.",
        "failed": "Processing failed",
        "select_video": "Choose video",
        "select_output": "Choose output folder",
        "log_title": "Status and log",
        "vision_hint": "Scene vision requires Ollama and qwen3-vl:4b. If the model is missing, the app clearly marks its fallback analysis.",
        "youtube": "YouTube landscape",
        "tiktok": "TikTok vertical",
        "facebook": "Facebook landscape",
        "instagram": "Instagram Reels vertical",
        "done_details": "Results saved to:\n{path}",
        "doctor_ok": "FFmpeg and FFprobe were found. You can start processing.",
        "doctor_fail": "Missing: {missing}. Install them and add them to PATH.",
        "overwrite_confirm": "{count} existing output file(s) will be overwritten. Continue?",
    },
}


def configure_bundled_ffmpeg(app_dir: Path | None = None) -> Path | None:
    """Expose the adjacent FFmpeg bundle to shutil.which and subprocess calls."""
    if app_dir is None:
        app_dir = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[1]
        )
    bundled_bin = app_dir / "ffmpeg" / "bin"
    if not bundled_bin.is_dir():
        return None
    current_entries = os.environ.get("PATH", "").split(os.pathsep)
    if str(bundled_bin) not in current_entries:
        os.environ["PATH"] = str(bundled_bin) + os.pathsep + os.environ.get("PATH", "")
    return bundled_bin


class ProcessingWorker(QObject):
    progress = Signal(int, str)
    log = Signal(str)
    succeeded = Signal(dict)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, input_path: str, output_dir: str, platforms: list[str], resolution: str,
                 transcribe: bool, analyze_scenes: bool, shorts_count: int, use_director: bool,
                 vision_url: str, vision_model: str, language: str,
                 logo_path: str | None = None, jingle_path: str | None = None,
                 caption_language: str = "source", dub_language: str = "none",
                 censor_sound: str = "none", censor_words: list[str] | None = None,
                 visual_style: str = "default", visual_effect: str = "none"):
        super().__init__()
        self.args = (input_path, output_dir, platforms, resolution, transcribe, "large-v3-turbo",
                     analyze_scenes, shorts_count, vision_url, vision_model)
        self.use_director = use_director
        self.language = language
        self.logo_path = logo_path
        self.jingle_path = jingle_path
        self.caption_language = caption_language
        self.dub_language = dub_language
        self.censor_sound = censor_sound
        self.censor_words = censor_words
        self.visual_style = visual_style
        self.visual_effect = visual_effect

    @Slot()
    def run(self) -> None:
        def report_progress(value: int, message: str) -> None:
            labels = {
                "ar": {
                    "probe": "فحص الفيديو وخصائصه…", "manifest": "تجهيز خطة الملفات…",
                    "transcribe": "تفريغ الكلام وإنشاء الترجمة…", "silence_detect": "اكتشاف فترات الصمت…",
                    "translation": "ترجمة المقاطع محليًا…", "voice_generation": "إنشاء الدبلجة بالصوت المثبت…",
                    "audio_censor": "تغطية الكلمات المحددة بالمؤثر المختار…",
                    "clean_render": "إنشاء النسخة المنقحة…", "scene_analysis": "تحليل المشاهد واختيار المقاطع…",
                    "director_plan": "إنشاء خطة المخرج المحلية…",
                    "write_report": "حفظ تقرير المعالجة…", "complete": "اكتملت جميع المراحل.",
                },
                "en": {
                    "probe": "Checking video properties…", "manifest": "Preparing output manifest…",
                    "transcribe": "Transcribing speech and generating captions…", "silence_detect": "Detecting silence…",
                    "translation": "Translating segments locally…", "voice_generation": "Synthesizing the translated voice…",
                    "audio_censor": "Covering selected words with the chosen sound…",
                    "clean_render": "Rendering the cleaned video…", "scene_analysis": "Analyzing scenes and selecting clips…",
                    "director_plan": "Creating the local Director plan…",
                    "write_report": "Writing the processing report…", "complete": "All stages completed.",
                },
            }
            message = labels.get(self.language, labels["en"]).get(message, message)
            if message.startswith("platform:"):
                platform = message.split(":", 1)[1]
                message = (f"رندر نسخة {platform}…" if self.language == "ar" else f"Rendering {platform} export…")
            elif message.startswith("promo:"):
                number = message.split(":", 1)[1]
                message = (f"رندر المقطع الترويجي {number}…" if self.language == "ar" else f"Rendering promotional clip {number}…")
            self.progress.emit(value, message)
            self.log.emit(message)

        try:
            report = process_video(
                *self.args, progress_callback=report_progress, use_director=self.use_director,
                logo_path=self.logo_path, jingle_path=self.jingle_path,
                caption_language=self.caption_language, dub_language=self.dub_language,
                censor_sound=self.censor_sound, censor_words=self.censor_words,
                visual_style=self.visual_style, visual_effect=self.visual_effect,
            )
            self.succeeded.emit(report)
        except Exception as exc:  # Surface processing errors in the UI instead of closing it.
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            self.finished.emit()


class LocalModelManagerWorker(QObject):
    progress = Signal(str, int)
    models_ready = Signal(object)
    completed = Signal(str)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, action: str, model: str = ""):
        super().__init__()
        self.action = action
        self.model = model

    @Slot()
    def run(self) -> None:
        try:
            client = OllamaLocalClient()
            if self.action == "list":
                self.models_ready.emit(client.list_models())
            elif self.action == "pull":
                from engine.first_run import (
                    DiskRequirement,
                    _verified_ollama_blobs,
                    check_disk_space,
                    ollama_manifest_layers,
                    ollama_models_dir,
                )

                storage = ollama_models_dir()
                layers = ollama_manifest_layers(self.model)
                existing_blobs = _verified_ollama_blobs(storage, layers)
                missing_bytes = sum(
                    size for digest, size in layers
                    if existing_blobs.get(digest) != size
                )
                if missing_bytes:
                    check_disk_space([DiskRequirement(storage, missing_bytes, f"Ollama model {self.model}")])

                def report(status: str, completed: int | None, total: int | None) -> None:
                    percent = int(completed * 100 / total) if completed is not None and total else 0
                    self.progress.emit(status, percent)

                client.pull_model(self.model, report)
                self.completed.emit(self.model)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.finished.emit()


class LocalModelManagerDialog(QDialog):
    def __init__(self, language: str, parent=None):
        super().__init__(parent)
        self.language = language if language in TEXT else "en"
        self.text = TEXT[self.language]
        self.thread: QThread | None = None
        self.worker: LocalModelManagerWorker | None = None
        self.active_action = ""
        self.active_model = ""
        self.last_error = ""
        self.installed_models: set[str] = set()
        self.setWindowTitle(self.text["models_title"])
        self.setMinimumWidth(620)

        layout = QVBoxLayout(self)
        intro = QLabel(self.text["models_intro"])
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.status_label = QLabel(self.text["models_checking"])
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.model_rows: dict[str, tuple[QLabel, QProgressBar, QPushButton]] = {}
        for spec in LOCAL_MODEL_CATALOG:
            row = QWidget(self)
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 6, 0, 6)
            heading = QHBoxLayout()
            description = QLabel(f"<b>{spec.display_name}</b><br>{self.text['models_role_' + spec.role]} · ~{spec.approximate_download_gb:.1f} GB")
            description.setWordWrap(True)
            button = QPushButton(self.text["models_pull"])
            button.clicked.connect(lambda checked=False, model=spec.name, size=spec.approximate_download_gb: self._confirm_pull(model, size))
            heading.addWidget(description, 1)
            heading.addWidget(button)
            row_layout.addLayout(heading)
            progress = QProgressBar()
            progress.setRange(0, 100)
            progress.setValue(0)
            row_layout.addWidget(progress)
            state = QLabel("")
            row_layout.addWidget(state)
            self.model_rows[spec.name] = (state, progress, button)
            layout.addWidget(row)

        note = QLabel(self.text["models_specs_note"])
        note.setWordWrap(True)
        layout.addWidget(note)
        space_note = QLabel(self.text["models_space_note"])
        space_note.setWordWrap(True)
        layout.addWidget(space_note)
        footer = QHBoxLayout()
        self.refresh_button = QPushButton(self.text["models_refresh"])
        self.refresh_button.clicked.connect(self._refresh_models)
        ollama_button = QPushButton(self.text["models_open_ollama"])
        ollama_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://ollama.com/download/windows")))
        self.close_button = QPushButton(self.text["models_close"])
        self.close_button.clicked.connect(self.accept)
        footer.addWidget(self.refresh_button)
        footer.addWidget(ollama_button)
        footer.addStretch(1)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.language == "ar" else Qt.LayoutDirection.LeftToRight)
        self._refresh_models()

    def _confirm_pull(self, model: str, size: float) -> None:
        answer = QMessageBox.question(
            self, self.text["models_title"],
            self.text["models_download_confirm"].format(model=model, size=f"{size:.1f}"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._start_task("pull", model)

    def _refresh_models(self) -> None:
        self.status_label.setText(self.text["models_checking"])
        self._start_task("list")

    def _start_task(self, action: str, model: str = "") -> None:
        if self.thread is not None and self.thread.isRunning():
            return
        self.active_action = action
        self.active_model = model
        self.last_error = ""
        self._set_busy(True)
        self.thread = QThread(self)
        self.worker = LocalModelManagerWorker(action, model)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_progress)
        self.worker.models_ready.connect(self._on_models_ready)
        self.worker.completed.connect(self._on_pull_complete)
        self.worker.failed.connect(self._on_task_error)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self._on_thread_finished)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def _set_busy(self, busy: bool) -> None:
        self.refresh_button.setEnabled(not busy)
        self.close_button.setEnabled(not busy)
        for model, (_state, _progress, button) in self.model_rows.items():
            button.setEnabled(not busy and model.casefold() not in self.installed_models)

    @Slot(str, int)
    def _on_progress(self, status: str, percent: int) -> None:
        if self.active_model in self.model_rows:
            state, progress, _button = self.model_rows[self.active_model]
            progress.setValue(max(0, min(percent, 100)))
            state.setText(self.text["models_progress"].format(status=status, percent=percent))
        self.status_label.setText(status)

    @Slot(object)
    def _on_models_ready(self, models: list[dict]) -> None:
        names = {str(item.get("name", item.get("model", ""))).casefold() for item in models}
        self.installed_models = names
        visible = sorted(name for name in names if name)
        self.status_label.setText(
            self.text["models_connected"].format(names=", ".join(visible) if visible else self.text["models_none"])
        )
        for model, (state, progress, button) in self.model_rows.items():
            installed = model.casefold() in names
            state.setText(self.text["models_installed"] if installed else "")
            progress.setValue(100 if installed else 0)
            button.setText(self.text["models_installed"] if installed else self.text["models_pull"])

    @Slot(str)
    def _on_pull_complete(self, model: str) -> None:
        self.status_label.setText(self.text["models_done"].format(model=model))

    @Slot(str)
    def _on_task_error(self, error: str) -> None:
        self.last_error = error
        self.status_label.setText(self.text["models_error"].format(error=error))

    @Slot()
    def _on_thread_finished(self) -> None:
        action = self.active_action
        self.thread = None
        self.worker = None
        self._set_busy(False)
        if action == "pull" and not self.last_error:
            self._refresh_models()
        elif action == "list" and self.last_error:
            self.status_label.setText(self.text["models_unavailable"])

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        if self.thread is not None and self.thread.isRunning():
            event.ignore()
            return
        event.accept()

    def accept(self) -> None:
        if self.thread is None or not self.thread.isRunning():
            super().accept()

    def reject(self) -> None:
        if self.thread is None or not self.thread.isRunning():
            super().reject()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        configure_bundled_ffmpeg()
        self.settings_store = QSettings("AutoCutAI", "AutoCutAIStudio")
        self.language = self.settings_store.value("language", "ar")
        if self.language not in TEXT:
            self.language = "ar"
        self.worker_thread: QThread | None = None
        self.worker: ProcessingWorker | None = None
        self.last_output_dir = ""
        self.platform_checks: dict[str, QCheckBox] = {}
        self._build_ui()
        self._apply_language()
        self._restore_settings()
        self._update_review_button_state()
        self._set_status(TEXT[self.language]["ready"])

    def _build_ui(self) -> None:
        self.setMinimumSize(560, 420)
        self.resize(960, 780)
        root = QWidget(self)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(28, 22, 28, 22)
        root_layout.setSpacing(14)

        header = QHBoxLayout()
        branding = QVBoxLayout()
        self.headline = QLabel()
        self.headline.setObjectName("headline")
        self.subtitle = QLabel()
        self.subtitle.setObjectName("subtitle")
        self.subtitle.setWordWrap(True)
        branding.addWidget(self.headline)
        branding.addWidget(self.subtitle)
        header.addLayout(branding, 1)
        self.models_button = QPushButton()
        self.models_button.clicked.connect(self._open_model_manager)
        header.addWidget(self.models_button, 0, Qt.AlignmentFlag.AlignTop)
        self.maintenance_button = QPushButton()
        self.maintenance_button.clicked.connect(self._open_maintenance_center)
        header.addWidget(self.maintenance_button, 0, Qt.AlignmentFlag.AlignTop)
        self.language_button = QPushButton()
        self.language_button.setObjectName("languageButton")
        self.language_button.clicked.connect(self._toggle_language)
        header.addWidget(self.language_button, 0, Qt.AlignmentFlag.AlignTop)
        root_layout.addLayout(header)

        self.beta_note = QLabel()
        self.beta_note.setObjectName("betaNote")
        self.beta_note.setWordWrap(True)
        root_layout.addWidget(self.beta_note)

        input_card = self._card()
        input_layout = QFormLayout(input_card)
        input_layout.setHorizontalSpacing(14)
        input_layout.setVerticalSpacing(10)
        self.input_group_title = QLabel()
        self.input_group_title.setObjectName("sectionTitle")
        input_layout.addRow(self.input_group_title)
        self.input_label = QLabel()
        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText(".mp4, .mov, .mkv…")
        self.input_browse = QPushButton()
        self.input_browse.clicked.connect(self._browse_video)
        self.input_row = self._row(self.input_edit, self.input_browse)
        input_layout.addRow(self.input_label, self.input_row)

        self.output_label = QLabel()
        self.output_edit = QLineEdit(str(Path.home() / "Videos" / "JamrigOutput"))
        self.output_browse = QPushButton()
        self.output_browse.clicked.connect(self._browse_output)
        self.output_row = self._row(self.output_edit, self.output_browse)
        input_layout.addRow(self.output_label, self.output_row)
        root_layout.addWidget(input_card)

        settings_card = self._card()
        settings_layout = QFormLayout(settings_card)
        settings_layout.setHorizontalSpacing(14)
        settings_layout.setVerticalSpacing(10)
        self.settings_group_title = QLabel()
        self.settings_group_title.setObjectName("sectionTitle")
        settings_layout.addRow(self.settings_group_title)
        self.platform_label = QLabel()
        platforms_widget = QWidget()
        platforms_layout = QHBoxLayout(platforms_widget)
        platforms_layout.setContentsMargins(0, 0, 0, 0)
        platforms_layout.setSpacing(12)
        for key in ("youtube", "tiktok", "facebook", "instagram"):
            checkbox = QCheckBox()
            checkbox.setChecked(key in {"youtube", "tiktok", "facebook"})
            self.platform_checks[key] = checkbox
            platforms_layout.addWidget(checkbox)
        platforms_layout.addStretch(1)
        settings_layout.addRow(self.platform_label, platforms_widget)

        self.resolution_label = QLabel()
        self.resolution_combo = QComboBox()
        self.resolution_combo.addItems(["1080p", "2K", "4K"])
        settings_layout.addRow(self.resolution_label, self.resolution_combo)
        self.visual_style_label = QLabel()
        self.visual_style_combo = QComboBox()
        for label, value in (("", "default"), ("", "high_contrast"), ("", "cinematic")):
            self.visual_style_combo.addItem(label, value)
        settings_layout.addRow(self.visual_style_label, self.visual_style_combo)
        self.visual_effect_label = QLabel()
        self.visual_effect_combo = QComboBox()
        for label, value in (("", "none"), ("", "fade"), ("", "soft_grade")):
            self.visual_effect_combo.addItem(label, value)
        settings_layout.addRow(self.visual_effect_label, self.visual_effect_combo)
        root_layout.addWidget(settings_card)

        extras_card = self._card()
        extras_layout = QVBoxLayout(extras_card)
        extras_layout.setSpacing(9)
        self.extras_group_title = QLabel()
        self.extras_group_title.setObjectName("sectionTitle")
        extras_layout.addWidget(self.extras_group_title)
        self.transcribe_check = QCheckBox()
        self.scenes_check = QCheckBox()
        self.scenes_check.toggled.connect(self._toggle_scene_options)
        self.use_director_check = QCheckBox()
        extras_layout.addWidget(self.transcribe_check)
        speech_form = QFormLayout()
        speech_form.setContentsMargins(0, 0, 0, 0)
        self.caption_label = QLabel()
        self.caption_combo = QComboBox()
        self.caption_combo.addItem("", "source")
        self.caption_combo.addItem("", "ar")
        self.caption_combo.addItem("", "en")
        self.caption_combo.addItem("", "bilingual")
        self.dub_label = QLabel()
        self.dub_combo = QComboBox()
        self.dub_combo.addItem("", "none")
        self.dub_combo.addItem("", "ar")
        self.dub_combo.addItem("", "en")
        self.censor_label = QLabel()
        self.censor_combo = QComboBox()
        for key, value in (("censor_none", "none"), ("censor_duck", "duck"),
                           ("censor_beep", "beep"), ("censor_mute", "mute")):
            self.censor_combo.addItem("", value)
        self.censor_words_label = QLabel()
        self.censor_words_edit = QLineEdit(", ".join(DEFAULT_CENSOR_TERMS))
        self.censor_hint = QLabel()
        self.censor_hint.setObjectName("hint")
        self.censor_hint.setWordWrap(True)
        self.caption_combo.currentIndexChanged.connect(self._speech_options_changed)
        self.dub_combo.currentIndexChanged.connect(self._speech_options_changed)
        self.censor_combo.currentIndexChanged.connect(self._censor_options_changed)
        speech_form.addRow(self.caption_label, self.caption_combo)
        speech_form.addRow(self.dub_label, self.dub_combo)
        speech_form.addRow(self.censor_label, self.censor_combo)
        speech_form.addRow(self.censor_words_label, self.censor_words_edit)
        extras_layout.addLayout(speech_form)
        self.translation_hint = QLabel()
        self.translation_hint.setObjectName("hint")
        self.translation_hint.setWordWrap(True)
        extras_layout.addWidget(self.translation_hint)
        extras_layout.addWidget(self.censor_hint)
        extras_layout.addWidget(self.scenes_check)
        extras_layout.addWidget(self.use_director_check)
        self.director_hint = QLabel()
        self.director_hint.setObjectName("hint")
        self.director_hint.setWordWrap(True)
        extras_layout.addWidget(self.director_hint)
        self.logo_check = QCheckBox()
        self.logo_edit = QLineEdit()
        self.logo_edit.setReadOnly(True)
        self.logo_browse = QPushButton()
        self.logo_browse.clicked.connect(self._browse_logo)
        self.logo_row = self._row(self.logo_edit, self.logo_browse)
        self.jingle_check = QCheckBox()
        self.jingle_edit = QLineEdit()
        self.jingle_edit.setReadOnly(True)
        self.jingle_browse = QPushButton()
        self.jingle_browse.clicked.connect(self._browse_jingle)
        self.jingle_row = self._row(self.jingle_edit, self.jingle_browse)
        self.branding_hint = QLabel()
        self.branding_hint.setObjectName("hint")
        self.branding_hint.setWordWrap(True)
        extras_layout.addWidget(self.logo_check)
        extras_layout.addWidget(self.logo_row)
        extras_layout.addWidget(self.jingle_check)
        extras_layout.addWidget(self.jingle_row)
        extras_layout.addWidget(self.branding_hint)
        scene_form = QFormLayout()
        scene_form.setContentsMargins(0, 0, 0, 0)
        self.shorts_label = QLabel()
        self.shorts_spin = QSpinBox()
        self.shorts_spin.setRange(1, 5)
        self.shorts_spin.setValue(3)
        scene_form.addRow(self.shorts_label, self.shorts_spin)
        self.vision_url_label = QLabel()
        self.vision_url_edit = QLineEdit("http://127.0.0.1:11434")
        self.vision_url_edit.setReadOnly(True)
        scene_form.addRow(self.vision_url_label, self.vision_url_edit)
        self.vision_model_label = QLabel()
        self.vision_model_edit = QLineEdit("qwen3-vl:4b")
        scene_form.addRow(self.vision_model_label, self.vision_model_edit)
        extras_layout.addLayout(scene_form)
        self.vision_hint = QLabel()
        self.vision_hint.setObjectName("hint")
        self.vision_hint.setWordWrap(True)
        extras_layout.addWidget(self.vision_hint)
        root_layout.addWidget(extras_card)
        self._toggle_scene_options(False)

        actions = QHBoxLayout()
        self.run_button = QPushButton()
        self.run_button.setObjectName("runButton")
        self.run_button.clicked.connect(self._start_processing)
        self.doctor_button = QPushButton()
        self.doctor_button.clicked.connect(self._check_tools)
        self.open_button = QPushButton()
        self.open_button.clicked.connect(self._open_output)
        self.open_button.setEnabled(False)
        self.review_button = QPushButton()
        self.review_button.setObjectName("reviewCoverSeoButton")
        self.review_button.clicked.connect(self._open_review_dialog)
        self.review_button.setEnabled(False)
        actions.addWidget(self.run_button)
        actions.addWidget(self.doctor_button)
        actions.addWidget(self.open_button)
        actions.addWidget(self.review_button)
        root_layout.addLayout(actions)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        root_layout.addWidget(self.progress_bar)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        root_layout.addWidget(self.status_label)

        self.log_title = QLabel()
        self.log_title.setObjectName("sectionTitle")
        root_layout.addWidget(self.log_title)
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(130)
        root_layout.addWidget(self.log_view, 1)

        root.setObjectName("scrollRoot")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: #f3f6fb; border: none; } QWidget#scrollRoot { background: #f3f6fb; }")
        scroll.setWidget(root)
        self.setCentralWidget(scroll)
        self.setStyleSheet("""
            QMainWindow { background: #f3f6fb; }
            QWidget { color: #14243a; font-size: 10pt; }
            QLabel#headline { font-size: 19pt; font-weight: 700; color: #10233f; }
            QLabel#subtitle { color: #617089; font-size: 10pt; }
            QLabel#betaNote { background: #fff6dc; color: #785915; border: 1px solid #f2dda0; border-radius: 8px; padding: 10px; }
            QLabel#hint { color: #5a6d86; font-size: 9pt; }
            QLabel#sectionTitle { font-weight: 700; font-size: 11pt; }
            QFrame#card { background: white; border: 1px solid #dfe7f1; border-radius: 12px; }
            QLineEdit, QComboBox, QSpinBox, QTextEdit { background: white; border: 1px solid #cbd6e4; border-radius: 6px; padding: 7px; }
            QPushButton { background: #e8eef7; border: 1px solid #d3deeb; border-radius: 7px; padding: 9px 14px; }
            QPushButton:hover { background: #dce8f7; }
            QPushButton#runButton { background: #1769d2; color: white; font-weight: 700; padding: 10px 20px; }
            QPushButton#runButton:hover { background: #1059b7; }
            QPushButton#runButton:disabled { background: #9fb6d3; }
            QPushButton#languageButton { background: white; }
            QProgressBar { background: white; border: 1px solid #d3deeb; border-radius: 6px; text-align: center; min-height: 18px; }
            QProgressBar::chunk { background: #2c7be5; border-radius: 5px; }
        """)

    @staticmethod
    def _card() -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        return frame

    @staticmethod
    def _row(edit: QLineEdit, button: QPushButton) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(edit, 1)
        layout.addWidget(button)
        return widget

    def _apply_language(self) -> None:
        text = TEXT[self.language]
        self.setWindowTitle(text["window_title"])
        QApplication.instance().setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if self.language == "ar" else Qt.LayoutDirection.LeftToRight
        )
        self.headline.setText(text["headline"])
        self.subtitle.setText(text["subtitle"])
        self.models_button.setText(text["models"])
        self.maintenance_button.setText(text["maintenance"])
        self.language_button.setText(text["language"])
        self.beta_note.setText(text["beta_note"])
        self.input_group_title.setText(text["input_group"])
        self.settings_group_title.setText(text["settings_group"])
        self.extras_group_title.setText(text["extras_group"])
        self.input_label.setText(text["input"])
        self.output_label.setText(text["output"])
        self.input_browse.setText(text["browse_file"])
        self.output_browse.setText(text["browse_folder"])
        self.platform_label.setText(text["platforms"])
        self.resolution_label.setText(text["resolution"])
        self.visual_style_label.setText(text["visual_style"])
        for index, key in enumerate(("style_default", "style_high_contrast", "style_cinematic")):
            self.visual_style_combo.setItemText(index, text[key])
        self.visual_effect_label.setText(text["visual_effect"])
        for index, key in enumerate(("effect_none", "effect_fade", "effect_soft_grade")):
            self.visual_effect_combo.setItemText(index, text[key])
        self.transcribe_check.setText(text["transcribe"])
        self.caption_label.setText(text["caption_language"])
        for index, key in enumerate(("caption_source", "caption_ar", "caption_en", "caption_bilingual")):
            self.caption_combo.setItemText(index, text[key])
        self.dub_label.setText(text["dub_language"])
        for index, key in enumerate(("dub_none", "dub_ar", "dub_en")):
            self.dub_combo.setItemText(index, text[key])
        self.censor_label.setText(text["censor_sound"])
        for index, key in enumerate(("censor_none", "censor_duck", "censor_beep", "censor_mute")):
            self.censor_combo.setItemText(index, text[key])
        self.censor_words_label.setText(text["censor_words"])
        self.censor_hint.setText(text["censor_hint"])
        self.translation_hint.setText(text["translation_hint"])
        self.scenes_check.setText(text["scenes"])
        self.use_director_check.setText(text["director"])
        self.director_hint.setText(text["director_hint"])
        self.logo_check.setText(text["logo_enable"])
        self.logo_browse.setText(text["logo_choose"])
        self.jingle_check.setText(text["jingle_enable"])
        self.jingle_browse.setText(text["jingle_choose"])
        self.branding_hint.setText(text["branding_hint"])
        self.shorts_label.setText(text["shorts_count"])
        self.vision_url_label.setText(text["vision_url"])
        self.vision_model_label.setText(text["vision_model"])
        self.vision_hint.setText(text["vision_hint"])
        self.run_button.setText(text["run"])
        self.doctor_button.setText(text["checking"])
        self.open_button.setText(text["open_folder"])
        self.review_button.setText(text["review_cover_seo"])
        self.log_title.setText(text["log_title"])
        for key, checkbox in self.platform_checks.items():
            checkbox.setText(text[key])
        self.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if self.language == "ar" else Qt.LayoutDirection.LeftToRight
        )

    def _restore_settings(self) -> None:
        self.output_edit.setText(self.settings_store.value("output_dir", self.output_edit.text()))
        self.logo_edit.setText(self.settings_store.value("logo_path", ""))
        self.jingle_edit.setText(self.settings_store.value("jingle_path", ""))
        self.logo_check.setChecked(self.settings_store.value("logo_enabled", False, type=bool))
        self.jingle_check.setChecked(self.settings_store.value("jingle_enabled", False, type=bool))
        caption_language = self.settings_store.value("caption_language", "source")
        caption_index = self.caption_combo.findData(caption_language)
        self.caption_combo.setCurrentIndex(max(0, caption_index))
        dub_language = self.settings_store.value("dub_language", "none")
        dub_index = self.dub_combo.findData(dub_language)
        self.dub_combo.setCurrentIndex(max(0, dub_index))
        censor_sound = self.settings_store.value("censor_sound", "none")
        censor_index = self.censor_combo.findData(censor_sound)
        self.censor_combo.setCurrentIndex(max(0, censor_index))
        self.censor_words_edit.setText(
            self.settings_store.value("censor_words", self.censor_words_edit.text())
        )
        self._censor_options_changed()
        resolution = self.settings_store.value("resolution", "1080p")
        index = self.resolution_combo.findText(resolution, Qt.MatchFlag.MatchFixedString)
        if index >= 0:
            self.resolution_combo.setCurrentIndex(index)
        visual_style = self.settings_store.value("visual_style", "default")
        style_index = self.visual_style_combo.findData(visual_style)
        self.visual_style_combo.setCurrentIndex(max(0, style_index))
        visual_effect = self.settings_store.value("visual_effect", "none")
        effect_index = self.visual_effect_combo.findData(visual_effect)
        self.visual_effect_combo.setCurrentIndex(max(0, effect_index))

    def _save_settings(self) -> None:
        self.settings_store.setValue("language", self.language)
        self.settings_store.setValue("output_dir", self.output_edit.text().strip())
        self.settings_store.setValue("logo_path", self.logo_edit.text().strip())
        self.settings_store.setValue("jingle_path", self.jingle_edit.text().strip())
        self.settings_store.setValue("logo_enabled", self.logo_check.isChecked())
        self.settings_store.setValue("jingle_enabled", self.jingle_check.isChecked())
        self.settings_store.setValue("caption_language", self.caption_combo.currentData())
        self.settings_store.setValue("dub_language", self.dub_combo.currentData())
        self.settings_store.setValue("censor_sound", self.censor_combo.currentData())
        self.settings_store.setValue("censor_words", self.censor_words_edit.text().strip())
        self.settings_store.setValue("resolution", self.resolution_combo.currentText())
        self.settings_store.setValue("visual_style", self.visual_style_combo.currentData())
        self.settings_store.setValue("visual_effect", self.visual_effect_combo.currentData())

    def _speech_options_changed(self, *_args) -> None:
        needs_transcript = self.caption_combo.currentData() != "source" or self.dub_combo.currentData() != "none"
        if needs_transcript:
            self.transcribe_check.setChecked(True)

    def _censor_options_changed(self, *_args) -> None:
        enabled = self.censor_combo.currentData() != "none"
        self.censor_words_edit.setEnabled(enabled)
        if enabled:
            self.transcribe_check.setChecked(True)

    def _set_status(self, message: str) -> None:
        self.status_label.setText(message)

    def _toggle_language(self) -> None:
        self.language = "en" if self.language == "ar" else "ar"
        self._apply_language()
        self._save_settings()

    def _open_model_manager(self) -> None:
        dialog = LocalModelManagerDialog(self.language, self)
        dialog.exec()

    def _open_maintenance_center(self) -> None:
        from app.maintenance_dialog import MaintenanceDialog

        dialog = MaintenanceDialog(self.language, self)
        dialog.exec()

    def _open_review_dialog(self) -> None:
        from app.review_dialog import CoverSeoReviewDialog

        output = Path(self.last_output_dir or self.output_edit.text().strip()).expanduser()
        try:
            dialog = CoverSeoReviewDialog(output, self.language, self)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, TEXT[self.language]["review_cover_seo"], f"{TEXT[self.language]['review_empty']}\n\n{exc}")
            return
        dialog.exec()

    def _update_review_button_state(self) -> None:
        output = Path(self.last_output_dir or self.output_edit.text().strip()).expanduser()
        self.review_button.setEnabled(
            (output / "seo_plan.json").is_file()
            and (output / "cover_plan.json").is_file()
        )

    def _browse_video(self) -> None:
        title = TEXT[self.language]["select_video"]
        path, _ = QFileDialog.getOpenFileName(
            self, title, self.input_edit.text(),
            "Video files (*.mp4 *.mov *.mkv *.avi *.webm *.m4v);;All files (*.*)"
        )
        if path:
            self.input_edit.setText(path)

    def _browse_output(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, TEXT[self.language]["select_output"], self.output_edit.text()
        )
        if path:
            self.output_edit.setText(path)
            self._update_review_button_state()

    def _browse_logo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, TEXT[self.language]["logo_choose"], self.logo_edit.text(),
            "Image files (*.png *.webp *.jpg *.jpeg);;All files (*.*)"
        )
        if path:
            self.logo_edit.setText(path)

    def _browse_jingle(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, TEXT[self.language]["jingle_choose"], self.jingle_edit.text(),
            "Audio files (*.wav *.mp3 *.m4a *.aac *.ogg *.flac);;All files (*.*)"
        )
        if path:
            self.jingle_edit.setText(path)

    def _toggle_scene_options(self, enabled: bool) -> None:
        for widget in (self.shorts_label, self.shorts_spin, self.vision_url_label,
                       self.vision_url_edit, self.vision_model_label, self.vision_model_edit,
                       self.vision_hint):
            if hasattr(self, "scenes_check"):
                widget.setEnabled(enabled)

    def _selected_platforms(self) -> list[str]:
        return [key for key, checkbox in self.platform_checks.items() if checkbox.isChecked()]

    def _ensure_translation_model(self, text: dict) -> bool:
        client = OllamaLocalClient()
        try:
            installed = client.list_models()
        except RuntimeError:
            answer = QMessageBox.question(
                self, text["run"], text["translation_ollama_missing"],
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
            self._open_model_manager()
            try:
                installed = client.list_models()
            except RuntimeError:
                return False
        model_names = {str(item.get("name", item.get("model", ""))).casefold() for item in installed}
        if DEFAULT_TRANSLATION_MODEL.casefold() in model_names:
            return True
        spec = next(item for item in LOCAL_MODEL_CATALOG if item.name == DEFAULT_TRANSLATION_MODEL)
        answer = QMessageBox.question(
            self, text["run"], text["translation_model_missing"].format(
                model=DEFAULT_TRANSLATION_MODEL, size=f"{spec.approximate_download_gb:.1f}"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        self._open_model_manager()
        try:
            installed = client.list_models()
        except RuntimeError:
            return False
        return DEFAULT_TRANSLATION_MODEL.casefold() in {
            str(item.get("name", item.get("model", ""))).casefold() for item in installed
        }

    def _check_tools(self) -> None:
        missing = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
        text = TEXT[self.language]
        if missing:
            QMessageBox.warning(self, text["checking"], text["doctor_fail"].format(missing=", ".join(missing)))
            self._append_log(text["doctor_fail"].format(missing=", ".join(missing)))
        else:
            QMessageBox.information(self, text["checking"], text["doctor_ok"])
            self._append_log(text["doctor_ok"])

    def _start_processing(self) -> None:
        text = TEXT[self.language]
        caption_language = self.caption_combo.currentData()
        dub_language = self.dub_combo.currentData()
        censor_sound = self.censor_combo.currentData()
        censor_words = [word.strip() for word in self.censor_words_edit.text().split(",") if word.strip()]
        if caption_language != "source" or dub_language != "none" or censor_sound != "none":
            self.transcribe_check.setChecked(True)
        if censor_sound != "none" and not censor_words:
            QMessageBox.warning(self, text["run"], text["censor_hint"])
            return
        source = Path(self.input_edit.text().strip()).expanduser()
        output = Path(self.output_edit.text().strip()).expanduser()
        if not source.is_file():
            QMessageBox.warning(self, text["run"], text["input_missing"])
            return
        if not str(self.output_edit.text()).strip():
            QMessageBox.warning(self, text["run"], text["output_missing"])
            return
        platforms = self._selected_platforms()
        if not platforms:
            QMessageBox.warning(self, text["run"], text["platform_missing"])
            return
        if (caption_language != "source" or dub_language != "none") and not self._ensure_translation_model(text):
            return
        if dub_language != "none" and not available_voice(dub_language):
            language_name = (
                ("العربية" if dub_language == "ar" else "الإنجليزية")
                if self.language == "ar" else
                ("Arabic" if dub_language == "ar" else "English")
            )
            QMessageBox.warning(self, text["run"], text["voice_missing"].format(language=language_name))
            return
        missing = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
        if missing:
            QMessageBox.warning(self, text["run"], text["tool_missing"])
            return
        if self.transcribe_check.isChecked() and importlib.util.find_spec("faster_whisper") is None:
            QMessageBox.warning(self, text["run"], text["whisper_missing"])
            return
        if self.transcribe_check.isChecked():
            answer = QMessageBox.question(
                self, text["run"], text["transcribe_download_confirm"],
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        if self.logo_check.isChecked() and not Path(self.logo_edit.text().strip()).is_file():
            QMessageBox.warning(self, text["run"], text["branding_missing"])
            return
        if self.jingle_check.isChecked() and not Path(self.jingle_edit.text().strip()).is_file():
            QMessageBox.warning(self, text["run"], text["branding_missing"])
            return

        output.mkdir(parents=True, exist_ok=True)
        expected_outputs = [
            output / f"{source.stem}.clean.mp4",
            output / f"{source.stem}.full_original{source.suffix or '.mp4'}",
            output / "processing_manifest.json",
            output / "processing_report.json",
            output / "evidence.json",
            output / "Evidence_Lab.html",
        ]
        expected_outputs.extend(output / f"{source.stem}.{platform}.mp4" for platform in platforms)
        if self.transcribe_check.isChecked():
            expected_outputs.extend([
                output / f"{source.stem}.captions.srt",
                output / f"{source.stem}.transcript.json",
            ])
        if self.scenes_check.isChecked() or self.use_director_check.isChecked():
            expected_outputs.extend(
                output / f"{source.stem}.promo_{index:02d}.mp4"
                for index in range(1, self.shorts_spin.value() + 1)
            )
        if self.use_director_check.isChecked():
            expected_outputs.extend([
                output / "director_plan.json",
                *(output / f"{source.stem}.{name}.mp4" for name in ("promo_hook", "promo", "story")),
                *(output / f"{source.stem}.{name}.timeline.json" for name in ("promo_hook", "promo", "story")),
            ])
        elif self.scenes_check.isChecked():
            expected_outputs.extend(
                output / f"{source.stem}.promo_{index:02d}.timeline.json"
                for index in range(1, self.shorts_spin.value() + 1)
            )
        existing = [path for path in expected_outputs if path.exists()]
        if existing:
            answer = QMessageBox.question(
                self, text["run"], text["overwrite_confirm"].format(count=len(existing)),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        self._save_settings()
        self.last_output_dir = str(output.resolve())
        self.progress_bar.setValue(0)
        self.log_view.clear()
        self._append_log(text["working"])
        self._set_status(text["working"])
        self.run_button.setEnabled(False)
        self.open_button.setEnabled(False)

        self._hb_start()
        self.worker_thread = QThread(self)
        self.worker = ProcessingWorker(
            str(source.resolve()), str(output.resolve()), platforms,
            {"2K": "2k", "4K": "4k"}.get(self.resolution_combo.currentText(), self.resolution_combo.currentText()),
            self.transcribe_check.isChecked(), self.scenes_check.isChecked(),
            self.shorts_spin.value(), self.use_director_check.isChecked(), self.vision_url_edit.text().strip(),
            self.vision_model_edit.text().strip(), self.language,
            self.logo_edit.text().strip() if self.logo_check.isChecked() else None,
            self.jingle_edit.text().strip() if self.jingle_check.isChecked() else None,
            caption_language, dub_language, censor_sound,
            censor_words if censor_sound != "none" else None,
            self.visual_style_combo.currentData(), self.visual_effect_combo.currentData(),
        )
        self.worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_progress)
        self.worker.log.connect(self._append_log)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
        self.worker.finished.connect(self.worker_thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker_thread.finished.connect(self._on_worker_finished)
        self.worker_thread.finished.connect(self.worker_thread.deleteLater)
        self.worker_thread.start()

    def _hb_start(self) -> None:
        import time as _time
        self._hb_t0 = _time.time()
        self._hb_n = 0
        if getattr(self, "_hb_timer", None) is None:
            self._hb_timer = QTimer(self)
            self._hb_timer.timeout.connect(self._hb_tick)
        self._hb_timer.start(500)

    def _hb_tick(self) -> None:
        import time as _time
        self._hb_n += 1
        secs = int(_time.time() - self._hb_t0)
        frames = ["●○○○", "○●○○", "○○●○", "○○○●", "○○●○", "○●○○"]
        self.progress_bar.setFormat("%p%   " + frames[self._hb_n % len(frames)] + "   " + "%02d:%02d" % (secs // 60, secs % 60))

    def _hb_stop(self) -> None:
        timer = getattr(self, "_hb_timer", None)
        if timer is not None:
            timer.stop()
        self.progress_bar.setFormat("%p%")

    @Slot(int, str)
    def _on_progress(self, value: int, message: str) -> None:
        self.progress_bar.setValue(value)
        self._set_status(message)

    @Slot(str)
    def _append_log(self, message: str) -> None:
        self.log_view.append(message)

    @Slot(dict)
    def _on_success(self, report: dict) -> None:
        text = TEXT[self.language]
        warnings = report.get("warnings") or []
        if warnings:
            self._append_log("\n".join(f"⚠ {warning}" for warning in warnings))
        self._append_log(json.dumps(report, ensure_ascii=False, indent=2))
        self.progress_bar.setValue(100)
        self._set_status(text["done_warn"] if warnings else text["done"])
        self.open_button.setEnabled(Path(self.last_output_dir).is_dir())
        self._update_review_button_state()
        QMessageBox.information(
            self, text["done"], text["done_details"].format(path=self.last_output_dir)
        )

    @Slot(str)
    def _on_failure(self, message: str) -> None:
        text = TEXT[self.language]
        self._append_log(message)
        self._set_status(text["failed"])
        QMessageBox.critical(self, text["failed"], message)

    @Slot()
    def _on_worker_finished(self) -> None:
        self._hb_stop()
        self.run_button.setEnabled(True)
        self.worker_thread = None
        self.worker = None

    def _open_output(self) -> None:
        if not self.last_output_dir:
            return
        path = Path(self.last_output_dir)
        path.mkdir(parents=True, exist_ok=True)
        if sys.platform.startswith("win"):
            import os
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", str(path)])
        else:
            import subprocess
            subprocess.Popen(["xdg-open", str(path)])

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        if self.worker_thread is not None and self.worker_thread.isRunning():
            QMessageBox.warning(
                self,
                TEXT[self.language]["window_title"],
                "المعالجة ما زالت تعمل. انتظر حتى تنتهي قبل إغلاق التطبيق."
                if self.language == "ar" else
                "Processing is still running. Wait for it to finish before closing the app.",
            )
            event.ignore()
            return
        self._save_settings()
        event.accept()


FIRST_RUN_STAGES = (
    "requirements", "storage", "ollama_detect", "ollama_install", "ollama_service",
    "deepseek", "vision", "translation", "whisper", "verification", "launch",
)
FIRST_RUN_STAGE_LABELS = {
    "ar": {
        "requirements": "فحص متطلبات الجهاز",
        "storage": "فحص مساحة التخزين على كل قرص",
        "ollama_detect": "اكتشاف Ollama",
        "ollama_install": "تثبيت Ollama الرسمي والتحقق من توقيعه",
        "ollama_service": "تشغيل خدمة Ollama والتحقق من API المحلي",
        "deepseek": "تنزيل DeepSeek R1 8B والتحقق منه",
        "vision": "تنزيل Qwen3-VL 4B والتحقق منه",
        "translation": "تنزيل Qwen2.5 3B والتحقق منه",
        "whisper": "تنزيل أوزان Whisper واختبار تحميلها محليًا",
        "verification": "التحقق النهائي من النماذج والملفات",
        "launch": "تجهيز استوديو JAMRIG",
    },
    "en": {
        "requirements": "Check device requirements",
        "storage": "Check free space on each drive",
        "ollama_detect": "Detect Ollama",
        "ollama_install": "Install official Ollama and verify its signature",
        "ollama_service": "Start Ollama and verify its local API",
        "deepseek": "Download and verify DeepSeek R1 8B",
        "vision": "Download and verify Qwen3-VL 4B",
        "translation": "Download and verify Qwen2.5 3B",
        "whisper": "Download Whisper weights and test local loading",
        "verification": "Verify all models and files",
        "launch": "Prepare the JAMRIG studio",
    },
}


def _format_transfer_bytes(value: int) -> str:
    amount = float(max(0, value))
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if amount < 1024 or unit == "TiB":
            return f"{amount:.1f} {unit}"
        amount /= 1024


class FirstRunSetupWorker(QObject):
    progress = Signal(str, str, object, object)
    succeeded = Signal()
    failed = Signal(str)
    finished = Signal()

    @Slot()
    def run(self) -> None:
        try:
            run_first_run_setup(lambda stage, status, done, total: self.progress.emit(stage, status, done, total))
            self.succeeded.emit()
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            self.finished.emit()


class FirstRunSetupDialog(QDialog):
    """Required, resumable first-run setup; the studio opens only after verification."""

    def __init__(self, language: str = "ar", parent=None):
        super().__init__(parent)
        self.language = language if language in FIRST_RUN_STAGE_LABELS else "en"
        self.thread: QThread | None = None
        self.worker: FirstRunSetupWorker | None = None
        self._success_pending = False
        self._running = False
        self._last_error = ""
        self.setWindowTitle("JAMRIG — إعداد أول تشغيل" if self.language == "ar" else "JAMRIG — First-run setup")
        self.setMinimumWidth(780)
        layout = QVBoxLayout(self)
        title = QLabel("تجهيز JAMRIG للاستخدام" if self.language == "ar" else "Preparing JAMRIG for use")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        layout.addWidget(title)
        intro = QLabel(
            "يلزم اتصال بالإنترنت ومساحة كافية. لن تحتاج إلى تنزيل النماذج يدويًا؛ لن يفتح الاستوديو إلا بعد التحقق من Ollama والنماذج وأوزان Whisper."
            if self.language == "ar" else
            "Internet access and sufficient disk space are required. Models are downloaded automatically; the studio opens only after Ollama, all models, and Whisper weights are verified."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.current_label = QLabel("جارٍ بدء الفحص…" if self.language == "ar" else "Starting checks…")
        self.current_label.setWordWrap(True)
        layout.addWidget(self.current_label)
        self.stage_rows: dict[str, tuple[QLabel, QProgressBar, QLabel]] = {}
        for stage in FIRST_RUN_STAGES:
            row = QWidget(self)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 1, 0, 1)
            name = QLabel(FIRST_RUN_STAGE_LABELS[self.language][stage])
            name.setMinimumWidth(285)
            name.setWordWrap(True)
            state = QLabel("بانتظار" if self.language == "ar" else "Waiting")
            state.setMinimumWidth(180)
            state.setWordWrap(True)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setFixedHeight(14)
            row_layout.addWidget(name, 2)
            row_layout.addWidget(state, 2)
            row_layout.addWidget(bar, 2)
            layout.addWidget(row)
            self.stage_rows[stage] = (state, bar, name)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #b42318;")
        layout.addWidget(self.error_label)
        footer = QHBoxLayout()
        footer.addStretch(1)
        self.retry_button = QPushButton("إعادة المحاولة" if self.language == "ar" else "Retry setup")
        self.retry_button.setVisible(False)
        self.retry_button.clicked.connect(self._start_setup)
        footer.addWidget(self.retry_button)
        layout.addLayout(footer)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.language == "ar" else Qt.LayoutDirection.LeftToRight)
        self._start_setup()

    def _start_setup(self) -> None:
        if self.thread is not None and self.thread.isRunning():
            return
        self._success_pending = False
        self._running = True
        self._last_error = ""
        self.error_label.clear()
        self.retry_button.setVisible(False)
        for state, bar, _name in self.stage_rows.values():
            state.setText("بانتظار" if self.language == "ar" else "Waiting")
            bar.setRange(0, 100)
            bar.setValue(0)
        self.current_label.setText("جارٍ التحقق من الملفات والخدمة الفعلية…" if self.language == "ar" else "Checking installed files and the live Ollama service…")
        self.thread = QThread(self)
        self.worker = FirstRunSetupWorker()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_progress)
        self.worker.succeeded.connect(self._on_succeeded)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self._on_thread_finished)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    @Slot(str, str, object, object)
    def _on_progress(self, stage: str, status: str, completed, total) -> None:
        if stage not in self.stage_rows:
            return
        state, bar, name = self.stage_rows[stage]
        if total is not None and completed is not None and int(total) > 0:
            done = max(0, int(completed))
            size = int(total)
            percent = max(0, min(100, int(done * 100 / size)))
            bar.setRange(0, 100)
            bar.setValue(percent)
            if stage == "whisper" and size >= 1024 * 1024:
                downloaded_text = _format_transfer_bytes(done)
                total_text = _format_transfer_bytes(size)
                remaining_text = _format_transfer_bytes(max(0, size - done))
                if self.language == "ar":
                    detail = f"تم تنزيل {downloaded_text} من {total_text} — متبقي {remaining_text}"
                else:
                    detail = f"{downloaded_text} of {total_text} downloaded — {remaining_text} remaining"
                state.setText(f"{status} — {percent}% · {detail}")
            else:
                state.setText(f"{status} — {percent}%")
        elif status in {"complete", "running", "ready"} or "verified" in status or "already installed" in status:
            bar.setRange(0, 100)
            bar.setValue(100)
            state.setText(status)
        else:
            bar.setRange(0, 0)
            state.setText(status)
        self.current_label.setText(name.text() + " — " + status)

    @Slot()
    def _on_succeeded(self) -> None:
        self._success_pending = True
        self.current_label.setText("اكتمل الإعداد والتحقق. جارٍ فتح الاستوديو…" if self.language == "ar" else "Setup verified. Opening the studio…")
        for state, bar, _name in self.stage_rows.values():
            state.setText("اكتمل" if self.language == "ar" else "Complete")
            bar.setRange(0, 100)
            bar.setValue(100)

    @Slot(str)
    def _on_failed(self, error: str) -> None:
        self._success_pending = False
        self._last_error = error
        lead = "فشل التجهيز. لم يتم فتح الاستوديو؛ راجع الخطأ ثم أعد المحاولة.\n" if self.language == "ar" else "Setup failed. The studio was not opened; review the error and retry.\n"
        self.error_label.setText(lead + error)
        self.current_label.setText("التجهيز متوقف عند المرحلة الفاشلة" if self.language == "ar" else "Setup stopped at the failed stage")

    @Slot()
    def _on_thread_finished(self) -> None:
        self._running = False
        self.thread = None
        self.worker = None
        if self._success_pending:
            super().accept()
        else:
            self.retry_button.setVisible(True)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        if self._running:
            QMessageBox.warning(
                self, self.windowTitle(),
                "التجهيز قيد التنفيذ؛ انتظر انتهاء المرحلة الحالية." if self.language == "ar" else "Setup is running. Wait for the current stage to finish.",
            )
            event.ignore()
            return
        event.accept()

    def reject(self) -> None:
        if not self._running:
            super().reject()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("jamrig")
    app.setOrganizationName("jamrig")
    app.setFont(QFont("Segoe UI", 10))
    setup_only = "--setup-only" in sys.argv[1:]
    require_setup = setup_only or (os.name == "nt" and getattr(sys, "frozen", False))
    if require_setup and not setup_is_ready():
        settings = QSettings("AutoCutAI", "AutoCutAIStudio")
        language = settings.value("language", "ar")
        dialog = FirstRunSetupDialog(str(language))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return 1
    if setup_only:
        return 0
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
