import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine.pipeline import process_video


def test_pipeline_smoke(tmp_path: Path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg is required")
    source = tmp_path / "input.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000", "-t", "1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source)
    ], check=True, capture_output=True)
    report = process_video(str(source), str(tmp_path / "out"), ["youtube"], "1080p")
    assert report["status"] == "completed"
    assert Path(report["outputs"]["youtube"]).exists()
    seo_plan = Path(report["seo_plan"])
    cover_plan = Path(report["cover_plan"])
    publish_package = Path(report["publish_packages"]["youtube"])
    assert seo_plan.is_file() and cover_plan.is_file() and publish_package.is_file()
    package = json.loads(publish_package.read_text(encoding="utf-8"))
    assert package["auto_upload"] is False
    assert package["user_approved"] is False
    assert package["publish_ready"] is False
