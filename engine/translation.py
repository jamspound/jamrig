from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from engine.local_models import DEFAULT_OLLAMA_URL, OllamaLocalClient
from engine.typography import normalize_caption_text, wrap_caption_text

DEFAULT_TRANSLATION_MODEL = "qwen2.5:3b"
TRANSLATION_BATCH_SIZE = 8


def detect_script(text: str) -> str:
    """Return ar/en based on the dominant alphabetic script in a transcript segment."""
    arabic = sum("\u0600" <= char <= "\u06ff" for char in text)
    latin = sum(char.isascii() and char.isalpha() for char in text)
    if arabic and arabic >= latin:
        return "ar"
    return "en"


def translate_segments(
    transcript: list[dict[str, Any]],
    target_language: str,
    *,
    model: str = DEFAULT_TRANSLATION_MODEL,
    client: OllamaLocalClient | None = None,
) -> list[dict[str, Any]]:
    """Translate caption segments through Ollama on localhost, preserving timing and metadata."""
    target = target_language.lower()
    if target not in {"ar", "en"}:
        raise ValueError("Translation target must be 'ar' or 'en'.")
    client = client or OllamaLocalClient(DEFAULT_OLLAMA_URL, timeout=1200.0)
    result = [dict(row) for row in transcript]
    for row in result:
        source_text = normalize_caption_text(row.get("source_text", row.get("text", "")))
        row["source_text"] = source_text
        row["source_language"] = row.get("source_language") or detect_script(source_text)
        row["target_language"] = target
        row["translated_text"] = None
        row["translation_confidence"] = None
        row["translation_review_status"] = "not_required"
        row["review_flags"] = list(row.get("review_flags", [])) if isinstance(row.get("review_flags", []), list) else []
    valid = [(index, str(row.get("text", "")).strip()) for index, row in enumerate(result)]
    # Preserve speech already in the requested script instead of asking the model to paraphrase it.
    valid = [(index, text) for index, text in valid if text and detect_script(text) != target]
    schema = {
        "type": "object",
        "properties": {"translations": {"type": "array", "items": {"type": "string"}}},
        "required": ["translations"],
        "additionalProperties": False,
    }
    for offset in range(0, len(valid), TRANSLATION_BATCH_SIZE):
        batch = valid[offset:offset + TRANSLATION_BATCH_SIZE]
        numbered = "\n".join(f"{number}. {text}" for number, (_index, text) in enumerate(batch, 1))
        language_name = "Arabic" if target == "ar" else "English"
        raw = client.chat(
            model,
            [
                {
                    "role": "system",
                    "content": (
                        f"Translate each numbered spoken-video transcript segment into {language_name}. "
                        "Preserve meaning, names, numbers, and tone. If a segment is already in the target language, "
                        "keep it natural and faithful. Do not add facts, explanations, labels, or quotation marks. "
                        "Return exactly one translated string per input, in the same order."
                    ),
                },
                {"role": "user", "content": numbered},
            ],
            json_schema=schema,
            temperature=0.0,
            context_tokens=4096,
            keep_alive="10m",
            timeout=1200.0,
        )
        try:
            payload = json.loads(raw)
            translated = payload["translations"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise RuntimeError("The local translation model returned invalid structured output.") from exc
        if not isinstance(translated, list) or len(translated) != len(batch):
            translated = []
            for _idx, _txt in batch:
                _raw = client.chat(
                    model,
                    [
                        {"role": "system", "content": f"Translate the user text into {language_name}. Preserve meaning, names, numbers and tone. Return JSON with one translated string only."},
                        {"role": "user", "content": "1. " + _txt},
                    ],
                    json_schema=schema, temperature=0.0, context_tokens=4096, keep_alive="10m", timeout=1200.0,
                )
                try:
                    _one = json.loads(_raw)["translations"]
                except (json.JSONDecodeError, KeyError, TypeError) as exc:
                    raise RuntimeError("The local translation model returned invalid structured output.") from exc
                if not isinstance(_one, list) or not _one:
                    raise RuntimeError("The local translation model returned the wrong number of translated segments.")
                translated.append(_one[0] if len(_one) == 1 else " ".join(str(x) for x in _one))
        for (index, _source), text in zip(batch, translated):
            if not isinstance(text, str) or not text.strip():
                text = _source
            clean_translation = normalize_caption_text(text)
            result[index]["text"] = clean_translation
            result[index]["translated_text"] = clean_translation
            result[index]["translation_review_status"] = "needs_review"
            result[index]["review_flags"].append("machine_translation_requires_human_review")
    return result


def prepare_caption_rows(
    transcript: list[dict[str, Any]],
    caption_language: str,
    *,
    model: str = DEFAULT_TRANSLATION_MODEL,
    client: OllamaLocalClient | None = None,
) -> list[dict[str, Any]]:
    """Select original, Arabic, English, or source-plus-opposite-language caption text."""
    mode = caption_language.lower()
    if mode == "source":
        return [dict(row) for row in transcript]
    if mode in {"ar", "en"}:
        result = translate_segments(transcript, mode, model=model, client=client)
        for row in result:
            row["display_text"] = row.get("text", "")
        return result
    if mode != "bilingual":
        raise ValueError("Caption language must be source, ar, en, or bilingual.")

    targets: dict[str, list[int]] = defaultdict(list)
    for index, row in enumerate(transcript):
        source_language = detect_script(str(row.get("text", "")))
        targets["en" if source_language == "ar" else "ar"].append(index)

    translated_by_index: dict[int, str] = {}
    for target, indices in targets.items():
        selected = [transcript[index] for index in indices]
        translated = translate_segments(selected, target, model=model, client=client)
        translated_by_index.update({index: row["text"] for index, row in zip(indices, translated)})

    result = []
    for index, original in enumerate(transcript):
        row = dict(original)
        original_text = str(original.get("text", "")).strip()
        translated_text = translated_by_index.get(index, "").strip()
        if detect_script(original_text) == "ar":
            row["text"] = f"{original_text}\n{translated_text}" if translated_text else original_text
        else:
            row["text"] = f"{translated_text}\n{original_text}" if translated_text else original_text
        row["source_text"] = original_text
        row["translated_text"] = translated_text or None
        row["target_language"] = "en" if detect_script(original_text) == "ar" else "ar"
        row["translation_review_status"] = "needs_review" if translated_text else "not_required"
        row["translation_confidence"] = None
        if translated_text:
            flags = list(row.get("review_flags", [])) if isinstance(row.get("review_flags", []), list) else []
            if "machine_translation_requires_human_review" not in flags:
                flags.append("machine_translation_requires_human_review")
            row["review_flags"] = flags
        row["display_text"] = row["text"]
        result.append(row)
    return result


def write_transcript_srt(transcript: list[dict[str, Any]], path: str | Path) -> Path:
    """Write caption rows (source or translated) as a standard UTF-8 SubRip file."""
    from engine.transcribe import _timestamp

    lines: list[str] = []
    number = 0
    for row in transcript:
        if not isinstance(row, dict):
            continue
        try:
            start, end = float(row.get("start", 0)), float(row.get("end", 0))
        except (TypeError, ValueError):
            continue
        text = wrap_caption_text(row.get("text", ""))
        if not text or end <= start:
            continue
        number += 1
        lines.extend([str(number), f"{_timestamp(start)} --> {_timestamp(end)}", text, ""])
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target
