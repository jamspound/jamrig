from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import sys

from engine.typography import normalize_caption_text, wrap_caption_text


def transcribe_to_srt(
    input_path: str | Path,
    output_dir: str | Path,
    model_name: str = "large-v3-turbo",
    language: str | None = "auto",
    device: str = "cuda",
    compute_type: str = "int8_float16",
) -> tuple[Path, Path]:
    """Transcribe in the detected spoken language; keep mixed-language wording unchanged."""
    model_reference: str | Path = model_name
    if model_name == "large-v3-turbo":
        from engine.first_run import has_whisper_weights, whisper_model_path

        local_model = whisper_model_path()
        if has_whisper_weights(local_model):
            model_reference = local_model
        elif os.name == "nt" and getattr(sys, "frozen", False):
            raise RuntimeError(
                f"Required Whisper weights are missing or incomplete at {local_model}. "
                "Restart JAMRIG setup before transcribing."
            )
    if isinstance(model_reference, Path) and model_reference.is_dir():
        _pre = model_reference / "preprocessor_config.json"
        if not _pre.exists():
            _pre.write_text('{"chunk_length": 30, "feature_extractor_type": "WhisperFeatureExtractor", "feature_size": 128, "hop_length": 160, "n_fft": 400, "n_samples": 480000, "nb_max_frames": 3000, "padding_side": "right", "padding_value": 0.0, "processor_class": "WhisperProcessor", "return_attention_mask": false, "sampling_rate": 16000}', encoding="utf-8")
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Optional dependency missing: install faster-whisper to enable transcription") from exc
    used_device = device
    used_compute_type = compute_type
    fallback_reason = None
    try:
        model = WhisperModel(str(model_reference), device=device, compute_type=compute_type)
    except Exception as exc:
        if not device.lower().startswith("cuda"):
            raise RuntimeError(f"Could not initialize faster-whisper on {device}: {exc}") from exc
        fallback_reason = f"{type(exc).__name__}: {exc}"[:500]
        try:
            model = WhisperModel(str(model_reference), device="cpu", compute_type="int8")
        except Exception as cpu_exc:
            raise RuntimeError(
                f"CUDA initialization failed ({fallback_reason}); CPU fallback also failed: {cpu_exc}"
            ) from cpu_exc
        used_device = "cpu"
        used_compute_type = "int8"
    detected_language = None if language in {None, "", "auto"} else language
    if used_device.lower().startswith("cuda"):
        try:
            import numpy as _np
            _probe_segments, _probe_info = model.transcribe(
                _np.zeros(16000, dtype=_np.float32), language="en", vad_filter=False
            )
            list(_probe_segments)
        except Exception as probe_exc:
            fallback_reason = f"{type(probe_exc).__name__}: {probe_exc}"[:500]
            del model
            model = WhisperModel(str(model_reference), device="cpu", compute_type="int8")
            used_device = "cpu"
            used_compute_type = "int8"
    segments, info = model.transcribe(
        str(input_path), language=detected_language, word_timestamps=True, vad_filter=True
    )
    rows = []
    srt_lines = []
    for segment in segments:
        text = normalize_caption_text(segment.text)
        if not text:
            continue
        rows.append({
            "start": segment.start,
            "end": segment.end,
            "text": text,
            "words": [
                {"start": w.start, "end": w.end, "word": w.word}
                for w in (segment.words or [])
            ],
        })
        srt_lines += [str(len(rows)), f"{_timestamp(segment.start)} --> {_timestamp(segment.end)}", text, ""]
    del segments, model
    gc.collect()
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(input_path).stem
    srt = out / f"{stem}.captions.srt"
    js = out / f"{stem}.transcript.json"
    srt.write_text("\n".join(srt_lines), encoding="utf-8")
    transcript_data = {
        "schema_version": 1,
        "language": getattr(info, "language", None) or "unknown",
        "language_probability": getattr(info, "language_probability", None),
        "duration": info.duration,
        "device": used_device,
        "compute_type": used_compute_type,
        "fallback_reason": fallback_reason,
        "segments": rows,
    }
    js.write_text(json.dumps(transcript_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return srt, js


def write_clip_srt(transcript: list[dict], start: float, end: float, path: str | Path) -> Path:
    """Write source-language captions re-timed to one short output."""
    lines = []
    number = 0
    for row in transcript:
        if not isinstance(row, dict):
            continue
        try:
            row_start, row_end = float(row.get("start", 0)), float(row.get("end", 0))
        except (TypeError, ValueError):
            continue
        text = wrap_caption_text(row.get("text", ""))
        overlap_start, overlap_end = max(start, row_start), min(end, row_end)
        if not text or overlap_end <= overlap_start:
            continue
        number += 1
        lines.extend([
            str(number),
            f"{_timestamp(overlap_start - start)} --> {_timestamp(overlap_end - start)}",
            text,
            "",
        ])
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def write_kept_srt(transcript: list[dict], keep_ranges: list[tuple[float, float]], path: str | Path) -> Path:
    """Retiming subtitles to match a silence-trimmed render that concatenates kept ranges."""
    rows = []
    offset = 0.0
    for keep_start, keep_end in keep_ranges:
        for row in transcript:
            if not isinstance(row, dict):
                continue
            try:
                row_start, row_end = float(row.get("start", 0)), float(row.get("end", 0))
            except (TypeError, ValueError):
                continue
            text = wrap_caption_text(row.get("text", ""))
            clipped_start, clipped_end = max(row_start, keep_start), min(row_end, keep_end)
            if text and clipped_end > clipped_start:
                rows.append((
                    offset + clipped_start - keep_start,
                    offset + clipped_end - keep_start,
                    text,
                ))
        offset += max(0.0, keep_end - keep_start)
    lines = []
    for index, (start, end, text) in enumerate(sorted(rows), start=1):
        lines.extend([str(index), f"{_timestamp(start)} --> {_timestamp(end)}", text, ""])
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def write_overlay_srt(text: str, duration: float, path: str | Path) -> Path:
    """Create a brief, reviewable top-of-frame keyword card for a promo."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = normalize_caption_text(text).replace("\n", " ")[:100]
    if clean and duration > 0:
        # Never extend an overlay beyond a short rendered clip.
        end = min(duration, 3.0)
        content = f"1\n{_timestamp(0)} --> {_timestamp(end)}\n{clean}\n" if end > 0 else ""
    else:
        content = ""
    target.write_text(content, encoding="utf-8")
    return target


def _timestamp(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"
