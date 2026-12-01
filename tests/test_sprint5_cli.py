from __future__ import annotations

import json

import pytest

from app import cli


def test_cli_exposes_and_forwards_visual_style_and_effect(monkeypatch, capsys):
    captured = {}

    def fake_process_video(*args, **kwargs):
        captured.update(kwargs)
        return {"ok": True}

    monkeypatch.setattr(cli, "process_video", fake_process_video)
    result = cli.main([
        "process", "--input", "source.mp4", "--output-dir", "out",
        "--visual-style", "cinematic", "--style-config", "style.json",
        "--visual-effect", "soft_grade",
    ])

    assert result == 0
    assert captured["visual_style"] == "cinematic"
    assert captured["style_config"] == "style.json"
    assert captured["visual_effect"] == "soft_grade"
    assert json.loads(capsys.readouterr().out) == {"ok": True}


def test_cli_rejects_unlisted_visual_effect():
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args([
            "process", "--input", "source.mp4", "--output-dir", "out",
            "--visual-effect", "drawtext=secret",
        ])
