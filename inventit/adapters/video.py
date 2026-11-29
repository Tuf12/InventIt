"""Idea-video path: draw-first walkthrough or upload MP4, trimmed with ffmpeg."""

from __future__ import annotations

import shutil
import subprocess
from typing import Any

from inventit.config import Settings


def _ffmpeg_status() -> dict[str, Any]:
    binary = shutil.which("ffmpeg")
    if not binary:
        return {
            "available": False,
            "binary": None,
            "libx264": False,
            "aac": False,
            "detail": "ffmpeg is not on PATH. Spoken walkthroughs need conversion to MP4 before Ember.",
        }
    try:
        completed = subprocess.run(
            [binary, "-hide_banner", "-version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        first = (completed.stdout or completed.stderr or "").splitlines()
        version_line = first[0].strip() if first else "ffmpeg found"

        codecs_run = subprocess.run(
            [binary, "-hide_banner", "-codecs"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        codecs_out = codecs_run.stdout or ""
        has_x264 = "libx264" in codecs_out
        has_aac = "aac" in codecs_out

        return {
            "available": True,
            "binary": binary,
            "libx264": has_x264,
            "aac": has_aac,
            "detail": f"{version_line} (libx264: {'yes' if has_x264 else 'no'}, aac: {'yes' if has_aac else 'no'})",
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "available": False,
            "binary": binary,
            "libx264": False,
            "aac": False,
            "detail": str(exc),
        }


def video_status(settings: Settings) -> dict[str, Any]:
    ffmpeg = _ffmpeg_status()
    return {
        "pipeline": "draw_first_record_walkthrough_mp4",
        "ffmpeg": ffmpeg,
        "ember_input": "mp4",
        "ember_output": "structured_spec_and_chat",
    }
