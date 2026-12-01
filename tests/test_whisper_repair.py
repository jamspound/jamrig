from __future__ import annotations

from pathlib import Path

import pytest

from engine import first_run
from engine.repair import repair_whisper_only


MODEL_SIZES = {"config.json": 2, "model.bin": 4, "tokenizer.json": 3, "vocabulary.json": 3}


def _prepare(monkeypatch, tmp_path: Path, *, fail_second_load: bool = False):
    target = tmp_path / "models" / "whisper" / "large-v3-turbo"
    target.mkdir(parents=True)
    (target / "keep-user-file.txt").write_text("previous model tree", encoding="utf-8")
    monkeypatch.setattr(first_run, "whisper_model_path", lambda: target)
    monkeypatch.setattr(first_run, "whisper_repository_file_sizes", lambda: MODEL_SIZES)
    monkeypatch.setattr(first_run, "check_disk_space", lambda _requirements: [])

    def snapshot(destination, *, report, file_sizes, force_download=False):
        assert destination.parent == target.parent
        assert set(file_sizes) == set(MODEL_SIZES)
        for name, size in file_sizes.items():
            (destination / name).write_bytes((name[0].encode("ascii") * size)[:size])
        report("whisper", "staged", sum(file_sizes.values()), sum(file_sizes.values()))
        return destination

    calls = []

    def loader(path):
        calls.append(Path(path))
        if fail_second_load and len(calls) == 2:
            raise RuntimeError("post-swap smoke test failed")
        return object()

    monkeypatch.setattr(first_run, "_snapshot_download", snapshot)
    monkeypatch.setattr(first_run, "load_whisper_from_local", loader)
    return target, calls


def test_whisper_repair_stages_verifies_and_keeps_previous_model_backup(monkeypatch, tmp_path: Path):
    target, calls = _prepare(monkeypatch, tmp_path)
    events = []
    result = repair_whisper_only(lambda message, done, total: events.append((message, done, total)), force=True)

    assert result.component == "whisper"
    assert result.status == "repaired"
    assert (target / "config.json").is_file()
    assert (target / "model.bin").stat().st_size == MODEL_SIZES["model.bin"]
    assert not (target / "keep-user-file.txt").exists()
    backups = list(target.parent.glob("large-v3-turbo.backup-*"))
    assert len(backups) == 1
    assert (backups[0] / "keep-user-file.txt").read_text(encoding="utf-8") == "previous model tree"
    assert len(calls) == 2
    assert calls[0] != target
    assert calls[1] == target
    assert events and events[-1][0] == "Whisper model repaired and loaded successfully"
    assert not list(target.parent.glob(".large-v3-turbo.repair-*"))


def test_whisper_repair_rolls_back_if_post_install_smoke_test_fails(monkeypatch, tmp_path: Path):
    target, calls = _prepare(monkeypatch, tmp_path, fail_second_load=True)
    with pytest.raises(RuntimeError, match="existing model was preserved/restored"):
        repair_whisper_only(force=True)

    assert len(calls) == 2
    assert (target / "keep-user-file.txt").read_text(encoding="utf-8") == "previous model tree"
    assert not (target / "config.json").exists()
    assert not list(target.parent.glob(".large-v3-turbo.repair-*"))
