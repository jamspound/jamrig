from __future__ import annotations

import argparse
import json
import shutil
import sys

from engine.audio_censor import CENSOR_SOUNDS
from engine.media import probe_media, write_manifest
from engine.pipeline import process_video


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jamrig", description="jamrig — local-first AI video studio")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Check local tools")
    for command in ("analyze", "process"):
        p = sub.add_parser(command)
        p.add_argument("--input", required=True)
        p.add_argument("--output-dir", required=True)
        p.add_argument("--platform", action="append", dest="platforms")
        p.add_argument("--resolution", choices=["1080p", "2k", "4k"], default="1080p")
        p.add_argument("--transcribe", action="store_true", help="Use optional faster-whisper")
        p.add_argument("--whisper-model", default="large-v3-turbo")
        p.add_argument("--analyze-scenes", action="store_true", help="Sample and analyze scenes with local Ollama")
        p.add_argument("--use-director", action="store_true", help="Create an advisory Director plan using local DeepSeek")
        p.add_argument("--use-council", action="store_true", help="Run sequential local creative roles and save a review-only council report")
        p.add_argument("--council-model", default="deepseek-r1:8b", help="Installed local Ollama text model for council roles")
        p.add_argument("--shorts-count", type=int, default=3)
        p.add_argument("--vision-base-url", default="http://127.0.0.1:11434", help="Local Ollama URL (loopback only)")
        p.add_argument("--vision-model", help="Vision model name")
        p.add_argument("--profile", help="Creative profile, e.g. Gaming, Finance, Business")
        p.add_argument("--spoken-language", choices=["auto", "ar", "en", "mixed"], default="auto")
        p.add_argument(
            "--caption-language", choices=["source", "ar", "en", "bilingual"], default="source",
            help="Caption script: source speech, Arabic, English, or source plus the other language",
        )
        p.add_argument("--caption-review-file", help="Optional edited caption_review.json; approved translations may then be rendered")
        p.add_argument("--dub-review-file", help="Optional edited dub_review.json; approved speech translations may then be synthesized")
        p.add_argument(
            "--dub-language", choices=["none", "ar", "en"], default="none",
            help="Optional local spoken translation using an installed Windows speech voice",
        )
        p.add_argument(
            "--censor-sound", choices=CENSOR_SOUNDS, default="none",
            help="Cover detected profanity with a synthetic duck quack, beep, silence, or leave audio unchanged",
        )
        p.add_argument(
            "--censor-words", nargs="+", default=None,
            help="Optional words/phrases to censor instead of the built-in Arabic/English list; quote phrases",
        )
        p.add_argument("--translation-model", default="qwen2.5:3b", help="Installed local Ollama translation model")
        p.add_argument("--logo", help="Optional transparent logo image for short edits")
        p.add_argument("--jingle", help="Optional opening-audio file for short edits")
        p.add_argument("--visual-style", choices=["default", "high_contrast", "cinematic"], default="default",
                       help="Built-in short-edit visual style")
        p.add_argument("--style-config", help="Optional JSON Brand Kit overrides; raw FFmpeg filters are not accepted")
        p.add_argument("--visual-effect", choices=["none", "fade", "soft_grade"], default="none",
                       help="Optional allowlisted short-edit video effect")
    return parser


def doctor() -> int:
    checks = {name: shutil.which(name) or False for name in ("ffmpeg", "ffprobe")}
    print(json.dumps({"checks": checks, "python": sys.version}, ensure_ascii=False, indent=2))
    return 0 if all(checks.values()) else 2


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "doctor":
        return doctor()
    platforms = args.platforms or ["youtube", "tiktok", "facebook"]
    if args.command == "analyze":
        info = probe_media(args.input)
        manifest = write_manifest(info, args.output_dir, args.resolution, platforms)
        print(f"Analyzed: {info.path}")
        print(f"Duration: {info.duration_seconds:.1f}s | {info.width}x{info.height} | {info.fps:.2f} fps")
        print(f"Manifest: {manifest}")
        return 0
    report = process_video(
        args.input, args.output_dir, platforms, args.resolution, args.transcribe,
        args.whisper_model, args.analyze_scenes, args.shorts_count,
        args.vision_base_url, args.vision_model, use_director=args.use_director,
        profile=args.profile, spoken_language=args.spoken_language,
        logo_path=args.logo, jingle_path=args.jingle,
        caption_language=args.caption_language, dub_language=args.dub_language,
        translation_model=args.translation_model,
        censor_sound=args.censor_sound, censor_words=args.censor_words,
        use_council=args.use_council, council_model=args.council_model,
        caption_review_file=args.caption_review_file,
        dub_review_file=args.dub_review_file,
        visual_style=args.visual_style,
        style_config=args.style_config,
        visual_effect=args.visual_effect,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
