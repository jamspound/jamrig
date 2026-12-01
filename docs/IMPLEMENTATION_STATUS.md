# Implementation status

## Working bootstrap and Beta desktop app

- Media probe via FFprobe and command-line `doctor` check.
- Configurable input/output, platform profiles, runtime estimate, and JSON processing manifest.
- Silence detection/removal and platform MP4 outputs (YouTube, TikTok, Facebook, Instagram).
- Local-only Ollama client on loopback, cloud-tag rejection, optional downloads for `deepseek-r1:8b` and `qwen3-vl:4b`, explicit consent, progress, and an estimated free-space check. Model weights are not bundled.
- Local Ollama vision analysis of sampled frames with safe fallback; remote vision endpoints are rejected.
- Optional `faster-whisper` speech transcription now auto-detects the spoken language. Captions preserve the spoken wording; transcript segments that contain both Arabic and Latin script are labeled mixed for planning.
- Director schema v2 identifies content profiles and plans four typed outputs. Hook, Promo and Story use validated, non-overlapping source ranges and render to separate files. Full Original is copied bit-for-bit from the input and is not modified by silence removal, logo or jingle.
- Category playbooks cover Gaming, Finance, Business, Technology, Education, Entertainment, Sports, Health, Travel and Food. Gaming vertical edits keep the complete gameplay frame over a blurred fill rather than cropping away HUD elements. Finance rules preserve dates/caveats and avoid buy/sell advice; Business rules retain figures and distinguish examples from general claims.
- Optional logo and opening-audio selection/toggles are available in the bilingual GUI and CLI. They apply to short edits only. Keyword overlays are removed unless their exact wording appears in transcript or scene summaries. The current jingle is user-supplied; generated music is not implemented.
- Clip-level spoken-language SRT and brief evidence-based overlay SRT are generated for short edits. Captions may still be inaccurate and need review.
- Bilingual PySide6 GUI, background processing worker, progress, output folder selection, tool checks, and overwrite warning.
- Windows build script downloads a pinned FFmpeg Essentials archive, verifies SHA-256, stages `ffmpeg.exe` and `ffprobe.exe` beside the application, and then includes them with Inno Setup.
- The Linux validation environment passes compile, config JSON, unit tests and `git diff --check` after changes. Windows packaging, actual target-GPU model runs and a Windows clean-install smoke test are not verified.

## Reliability foundation (in progress)

- Added structured error metadata in `core/errors.py` and atomic, input/settings-hashed stage checkpoints in `core/checkpoints.py`.
- Added a read-only diagnostic and explicitly injected repair-action boundary in `engine/repair.py`; no repair deletes or replaces user data by default.
- Hugging Face progress now uses a non-null quiet stream instead of relying on `sys.stderr`, while GUI progress continues through the callback.
- These primitives are not yet wired through every pipeline stage or exposed as a complete Maintenance Center. Windows packaging and clean-install validation remain unverified.

## Evidence foundation

- Added `core/evidence.py` with a typed, validated Evidence Graph, separate transcript/scene fingerprints plus a whole-graph hash, time-range lookup, evidence IDs and stale-plan detection.
- Added JSON Schemas for Evidence Graph, transcript segments and scenes. New transcript output includes `schema_version: 1` while retaining existing fields.
- The processing pipeline writes `evidence.json` and a self-contained Arabic/RTL `Evidence_Lab.html`; output plans carry overlapping evidence IDs and the transcript hash. The Brain Report links to the Evidence Lab.
- Evidence IDs indicate temporal/source traceability only; they do not certify that a claim is true or a decision is approved. The report can display available records of all schema categories, but speaker diarization, OCR/visual-text extraction, claims/topics and human decision/debate UI remain future work.

## Council foundation

- Added typed proposal, debate, and creative-decision contracts with evidence-hash/reference validation, duplicate detection, deterministic provisional reconciliation, conflict records, and explicit approve/reject transitions.
- Added sequential local Ollama roles (Context Editor, Story Editor, Skeptic/Fact Checker, Technical Director by default). Each receives a bounded Evidence Graph excerpt and must return schema-shaped JSON; role output remains a proposal and is never sent directly to FFmpeg.
- Added optional `process --use-council [--council-model ...]`; a successful run writes `council_report.json`. Unsupported evidence blocks approval; a helper reports critical final-render blockers.
- Limits: this is not yet the full Council Arena UI; no local Ollama role was run in this sandbox; reconciliation is a deterministic provisional ranker, not a separate Executive Producer model; human review is currently exposed through an API, not the GUI; the render pipeline does not yet enforce the helper's blocker list, and no council output is automatically applied to rendering.

## Arabic and Audio foundation

- Added `engine/typography.py` with conservative NFC normalization (without pre-shaping Arabic), preservation of Arabic joining/direction controls, word-boundary wrapping, validated `SubtitleCue` records, stable cue IDs, review JSON, and stale-review checks against cue ID, source text, and timing.
- Translation rows now retain `source_text` separately from `translated_text`; generated translations are explicitly `needs_review` and carry a review flag. The processing pipeline emits `caption_review.json` and, for dubbing, `dub_review.json`. CLI options `--caption-review-file` and `--dub-review-file` apply a human-edited review file on a subsequent run. Unapproved/rejected translations are withheld from platform burns and speech synthesis; a regression test verifies that retimed SRT cannot bypass this gate. Source-mode captions remain available without translation approval.
- Added `schemas/caption.schema.json`, `engine/audio_plan.py`, and `schemas/audio_plan.schema.json`. FFprobe records the number of audio streams. The plan records streams conservatively as `unknown`; it does not infer speaker/game/music roles. A single stream is labeled `mixed_source` and carries a warning; multiple streams are counted but their roles are not inferred.
- Dubbing supports plan-driven source/dub gain and optional FFmpeg sidechain compression. This attenuates or ducks the **whole original mix**; it does not separate a speaker from game audio. Windows SAPI voices remain required for speech synthesis.
- Validation in this Linux sandbox: `QT_QPA_PLATFORM=offscreen python3 -m pytest -q` — 99 passed; `python3 -m compileall -q app core engine tests` passed; `python3 -m app.cli process --help` exposes both review-file flags; `git diff --check` passed. A separate temporary FFmpeg/libass render of Arabic text using the installed Noto Sans Arabic font produced a readable 640x360 sample frame. This was a minimal renderer smoke test, not a visual test of JAMRIG's full pipeline, actual footage, Windows fonts, or an installed Windows SAPI voice.
- Limits: caption/dub review is file-based in the CLI/API; no GUI review editor is wired. The pipeline's built-in caption styles are not yet a complete Arabic typography/safe-area system, and no licensed font is bundled or verified for Windows. There is no speaker diarization or source separation; no Windows, RTX, local translation-model, or actual dubbing run was performed.

## Sprint 5 — Timeline and Visuals (implementation in this branch)

- Added typed Timeline, track, clip, and reversible edit-command contracts with source-bound, duration, speed, crop, and evidence-reference validation, plus JSON Schema contracts.
- Hook, Promo, and Story short outputs now receive matching single-source Timeline metadata. The FFmpeg renderer checks the Timeline range, track count, speed, caption/overlay sidecar durations, and rejects unsupported tracks/transitions/crop parameters rather than silently accepting them. It is intentionally not a multi-clip renderer or interactive Timeline editor.
- Added `default`, `high_contrast`, and `cinematic` visual styles; contrast checks, safe margins, font-family validation/fallback reporting, category accents, and logo placement options. Added optional allowlisted `fade` and `soft_grade`; raw user-supplied FFmpeg filter strings are not accepted.
- Added `--visual-style`, `--style-config`, and `--visual-effect` CLI/GUI choices. Overlay SRT duration is capped to both three seconds and the actual source clip duration. Translated caption output continues to use the existing approval gate; no Sprint 5 bypass is intended.
- Full Original remains copied directly from source and is not passed through the short renderer or Sprint 5 effects. The Sprint 5 attachment document is not part of the repository; the tracked historical `docs/AI_HANDOFF_AR.pdf` is untouched.
- Linux validation: `QT_QPA_PLATFORM=offscreen python3 -m pytest -q` — 121 passed; `python3 -m compileall -q app core engine tests`, `python3 -m app.cli process --help`, all JSON Schema checks, example-config JSON parsing, and `git diff --check` passed.
- FFmpeg smoke test: a synthetic 4-second source rendered through the Timeline path with Arabic captions, an Arabic overlay, high-contrast style, `fit_blur`, and allowlisted fade. FFprobe reported 4.000 s, H.264/yuv420p video at 320x568, and AAC audio; a frame was visually checked with installed Noto Sans Arabic. This does not verify JAMRIG against production footage or a Windows font stack.
- The remote branch was at zero ahead/behind immediately before the local Sprint 5 commit. The commit is ready locally, but GitHub rejected the push with HTTP 403 (permission denied); the remote branch was not changed. Windows packaging, GPU/RTX, Windows SAPI, and clean Windows installation have not been tested in this Linux sandbox.

## Sprint 6 — Cover Studio, SEO and publishing packages (foundation)

- Added evidence-linked CoverCandidate contracts, weighted scoring (readability 35%, truthfulness 30%, subject clarity 20%, brand fit 10%, curiosity 5%), three-to-five unapproved alternatives, and bounded Pillow PNG drafts rendered from a source still. Pillow is declared as a dependency; Arabic layout uses Pillow RAQM when available and installed font fallbacks.
- Added offline extractive SEO proposals linked to evidence IDs, including up to three distinct literal title alternatives, a description, a hook, a keyword/hashtag and cover text. Risk signals are surfaced; the system does not generate ranking/viral promises or approve copy.
- Integrated `seo_plan.json`, `cover_plan.json`, cover PNG drafts under `covers/`, and review-only per-platform manifests in `publish_packages/` into the pipeline. Manifests do not copy media, call platform APIs or upload/publish. Each remains `user_approved: false`, `auto_upload: false`, `publish_ready: false` until external human review.
- Added JSON schemas for Cover Candidate, Cover Plan, SEO proposals and platform package manifests. Focused validation: 24 tests across Cover Studio, SEO, publishing and pipeline smoke tests passed; full suite: `QT_QPA_PLATFORM=offscreen python3 -m pytest -q` — 144 passed. `compileall`, CLI `process --help`, all schema JSON parsing/Draft 2020-12 meta-schema checks, and `git diff --check` passed.
- FFmpeg smoke test generated a 2-second synthetic source and rendered three 1280×720 Arabic PNG draft covers through actual frame extraction and Pillow RAQM; outputs opened as PNG and all remained unapproved. This checks the cover rendering path, not visual quality on production footage.
- Historical Sprint 6 limits were partly addressed by the follow-up work below. The renderer still overlays text and panels only; it does not remove backgrounds, detect/track subjects, or select an optimal frame. SEO remains evidence-extractive rather than platform-adapted. Empty evidence produces no proposals/drafts and publishing remains blocked. A GUI workflow does not replace real-footage quality review.

## Sprint 6 follow-up — review and maintenance UI

- Added bilingual GUI review of cover drafts and evidence-linked SEO proposals, with explicit local selection and human confirmation. Platform reviews are saved separately from generated packages and are fingerprinted against SEO/cover plans, processing report, package manifest, and recommended video metadata. A changed or unverifiable fingerprint clears the old checkbox and requires review again.
- Added bilingual Maintenance & Repair UI with component diagnostics, repair of Whisper only, one-at-a-time Ollama model download, and a link to official releases for manual application updates. Whisper repair stages the download, validates and tests it before replacement, and preserves the prior weights for recovery.
- Hard safety limits remain: review records never set `auto_upload` or `publish_ready` to true, the app does not upload or publish, and the application update button is informational/manual rather than a self-updater. There is no application-update rollback mechanism.
- Verification in this Sandbox: complete suite `QT_QPA_PLATFORM=offscreen pytest -q` — 154 passed. Focused FFmpeg/pipeline/cover/timeline checks — 31 passed. `python -m compileall -q app core engine tests` and `git diff --check` passed after the code and documentation updates. `jsonschema` is declared in `requirements-dev.txt` so schema tests are reproducible.
- This environment is Linux `aarch64`; no Windows 10/11 x64 installer build, clean Windows installation, Windows SAPI/font test, or test on production footage was performed. No new release artifact was built here.
- GitHub fork access is read-only (`READ`); the working changes are local and have not been pushed. A Windows CI build and new installation URL therefore cannot be claimed for these changes. See `docs/KNOWN_ISSUES_AR.md` for delivery constraints and the older published installer distinction.

## Beta limitations and next gates

1. Build and smoke-test the packaged app on clean Windows 10/11 x64. Not verified from the current Linux environment; the follow-up changes do not have a new installer.
2. The bundled Gyan FFmpeg build is GPLv3; retain third-party license notices and corresponding-source/build information before redistribution.
3. Long-form keep/remove decisions remain review-only and are not applied to Full Original.
4. Arabic caption rendering depends on FFmpeg/libass/fonts installed in the target build; professional caption styling and bundled licensed fonts are not yet verified.
5. No actual Ollama model has been run in this Linux sandbox or measured on the target RTX 4060 Ti; model output and fallback behavior still require Windows/RTX verification.
6. Gaming framing preserves the complete landscape frame but does not track the player, cursor, faces or action; user review is required for composition.
7. The app accepts a user-provided opening jingle but does not compose or generate new music. Quality review/repair loops, phone control and advanced automatic effects remain future work.
8. Topic overlays and keyword plans are editorial suggestions, not a promise of Google/YouTube indexing, ranking, leads or sales. Review wording for accuracy and platform policy.

Do not describe the Beta as fully autonomous, self-updating, or as a Windows-tested release until the corresponding Windows build and clean-machine test pass.
