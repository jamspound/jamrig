# jamrig

jamrig is a local-first Arabic/English video studio for Windows. The bilingual desktop app and CLI support automatic speech transcription, locally translated Arabic or English captions, bilingual captions, optional spoken translation using Windows speech voices, local Ollama planning, scene analysis, optional duck/beep/mute profanity censoring, three separately planned short edits, an unchanged full-source copy, optional branding, silence detection, and platform-oriented exports.

> **Beta scope:** Director renders separate Hook, Promo and Story clips and preserves Full Original unchanged. Long-form keep/remove suggestions remain review-only. The packaged Windows first-run setup installs or starts Ollama and prepares the three local AI models plus Whisper weights before opening the studio. Source/developer runs can still use the optional model manager. Dubbing uses an installed Windows SAPI voice. Review captions and audio before publishing. The setup executable is built on a Windows runner; unsigned SmartScreen warnings may occur.

## Beta desktop app

Choose a video, output folder, platforms and resolution. Select the on-screen text independently: original speech, Arabic translation, English translation or source plus translation. You may also select Arabic or English voice dubbing, or leave it disabled. Translation uses the local `qwen2.5:3b` model after confirmation; dubbing uses the matching speech voice installed in Windows. Enable scene analysis for visual context, then enable Director to create and render three independent edits.

The optional logo and opening-jingle checkboxes let you select or disable each asset. They apply to short edits only. The jingle is a user-supplied audio file; the app does not generate new music yet. The full-original file remains unchanged. Keyword overlays are restricted to terms found in the transcript or scene evidence; the app does not promise search ranking or insert unrelated terms.

Choose **Duck quack**, **Beep**, or **Mute** to cover recognized profanity and phrases in edited audio. The editable list includes English and Arabic defaults such as `fuck`, `فك`, and `يا كلب`. This uses Whisper's word timings, so recognition can miss or mishear speech; review the result. It applies to platform exports and short edits, including dubbed audio. Full Original remains an exact copy without censorship.

### Four outputs

- `*.promo_hook.mp4`: short, evidence-led opening hook.
- `*.promo.mp4`: standalone promotional edit with a truthful message.
- `*.story.mp4`: short narrative that retains necessary context and payoff.
- `*.full_original.<source extension>`: exact copy of the complete input file.

The three short edits use different, non-overlapping source intervals. Their target durations adapt to shorter inputs. Review `director_plan.json`, `four_output_plan.json`, and `processing_report.json` before publishing. See [docs/DIRECTOR_OUTPUTS_AR.md](docs/DIRECTOR_OUTPUTS_AR.md) for activation steps, category playbooks, CLI use and limitations.

### Sprint 5 visual options

The short-edit renderer writes typed Timeline metadata for each output, applies a selectable visual style, and can apply only the supported `fade` and `soft_grade` effects. `default`, `high_contrast`, and `cinematic` are available as presets; a JSON style config may override fonts, colors, safe margins and logo placement. See [`configs/style.example.json`](configs/style.example.json).

```powershell
python -m app.cli process --input "C:\Videos\raw.mp4" --output-dir "C:\Videos\JamrigOutput" `
  --platform youtube --use-director --visual-style high_contrast `
  --style-config configs/style.example.json --visual-effect fade
```

This is not a full interactive Timeline editor or a multi-clip compositor: each Hook, Promo or Story render uses one source-video interval. Non-1x speed, transitions, unsupported tracks, raw FFmpeg filters, and mismatched caption/overlay sidecars are rejected rather than silently ignored. Visual effects are optional and only run on short edits. Full Original remains a byte-for-byte copy and never enters this renderer. Translated captions remain subject to the existing approval gate; review caption output before publication.

### Sprint 6 — review-only covers, SEO and publishing manifests

Each processing run writes `seo_plan.json`, `cover_plan.json`, and one `publish_packages/<platform>/publish_package.json` for each selected platform. SEO suggestions are extractive and evidence-linked (up to three title alternatives); cover drafts use sampled source frames and evidence-linked wording, with PNG previews under `covers/`. Proposals remain unapproved until a person reviews them in **Review cover & SEO**. Local per-platform review records include an input fingerprint; if processing files change, the old approval is cleared and must be reviewed again. The cover renderer adds layout, color panels and text only; it does not detect/track subjects or remove backgrounds. These manifests and reviews do not call platform APIs, copy/upload videos, or publish. Platform-specific metadata adaptation remains future work. Without transcript or scene evidence, plans may be empty and packages remain blocked.

### Maintenance and repair

The bilingual **Maintenance & Repair** window checks local components, can repair Whisper weights through a staged download and validation before replacement (retaining the prior weights for recovery), and can download one Ollama model at a time. Its application-update action opens the official releases page for a manual update; it is not an in-app self-updater and does not roll back the application. Repair tools do not upload or publish user media.

### Windows packaging

See [installer/README_WINDOWS.md](installer/README_WINDOWS.md) and the [first-run setup guide](docs/WINDOWS_FIRST_RUN_AR.md). The setup bundles the app, faster-whisper runtime and FFmpeg. Before the installer reports success, its required setup stage discovers or installs signed Ollama, starts the local API, downloads the three required Ollama models and the local Whisper weights, then verifies them. This needs Internet access and substantial free disk space; users do not download models manually. The downloadable Windows setup and SHA-256 file are published on [GitHub Releases](https://github.com/jamspound/jamrig/releases). Read [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before redistribution.

### Run from source

Requirements: Python 3.11+ and FFmpeg/FFprobe on `PATH`. Install Whisper and Windows TTS extras for transcription and dubbing:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[whisper,tts]"
python -m app.gui
```

For a source/developer run, install Ollama from [ollama.com/download/windows](https://ollama.com/download/windows), start its local service, then use **Manage local AI models** in the app. The manager offers DeepSeek R1 8B for planning, Qwen3-VL 4B for visual scene analysis, and Qwen2.5 3B for Arabic/English translation. See [local model sizes, roles and license notes](docs/LOCAL_AI_MODELS_AR.md). First downloads need Internet and disk space; inference runs on the computer. The app blocks non-loopback Ollama URLs and explicit cloud model tags. On an 8 GB GPU, use one AI stage at a time. For the packaged Windows build, the required setup runs automatically before the studio opens.

To run the CLI:

```powershell
python -m app.cli doctor
python -m app.cli analyze --input "C:\Videos\raw.mp4" --output-dir "C:\Videos\JamrigOutput"
python -m app.cli process --input "C:\Videos\raw.mp4" --output-dir "C:\Videos\JamrigOutput" --platform youtube --resolution 1080p
```

To cover specific words with a duck quack (this CLI option replaces the default censor list):

```powershell
python -m app.cli process --input "C:\Videos\raw.mp4" --output-dir "C:\Videos\JamrigOutput" --platform youtube --censor-sound duck --censor-words fuck "يا كلب"
```

To enable Arabic/English translation and voice dubbing, install and run Ollama, then download `qwen2.5:3b` from Model Manager. To create English text and Arabic dubbed audio, run:

```powershell
python -m app.cli process `
  --input "C:\Videos\gameplay.mp4" `
  --output-dir "C:\Videos\JamrigOutput" `
  --platform youtube --transcribe --analyze-scenes --use-director `
  --caption-language en --dub-language ar `
  --profile Gaming --logo "C:\Brand\logo.png" --jingle "C:\Brand\intro.wav"
```

Remove `--logo` or `--jingle` to disable the respective asset. In the GUI, use their independent checkboxes and file buttons. Set `--profile Finance` or `--profile Business` for those categories; automatic detection also covers Technology, Education, Entertainment, Sports, Health, Travel and Food. Finance edits preserve risk/date context and do not turn commentary into buy/sell advice. Business edits retain figures and avoid turning one example into a general promise.

Whisper detects the dominant spoken language automatically. Translation and dubbing do not alter Full Original. Windows speech voices depend on the language packs installed on the PC. Automatic transcription and translation can misrecognize accents, overlapping speech, names and game audio; review them before publication. YouTube recommends accurate, concise titles and relevant descriptions and warns against misleading metadata and repetitive automated content. Relevant wording may help discoverability, but Google/YouTube indexing and ranking are not guaranteed.

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The pipeline does not modify the source video. It writes a manifest and `processing_report.json` in the selected output folder. Silence removal is still used for platform exports, but it is not applied to Full Original.

## License

Project bootstrap code: MIT. Third-party libraries, FFmpeg builds, models, fonts, and assets retain their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
