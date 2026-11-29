"""Idea-video path: draw-first walkthrough or uploaded clip, trimmed to compact MP4 with ffmpeg."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from inventit.config import Settings


class VideoProcessingError(RuntimeError):
    """Raised when ffmpeg is unavailable or the video cannot be processed into a valid MP4."""


_SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9]+(?:\.[0-9]+)?)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)")
_FREEZE_START_RE = re.compile(r"freeze_start:\s*([0-9]+(?:\.[0-9]+)?)")
_FREEZE_END_RE = re.compile(r"freeze_end:\s*([0-9]+(?:\.[0-9]+)?)")
_TIME_PROGRESS_RE = re.compile(r"time=(\d{2}):(\d{2}):(\d{2}(?:\.\d+)?)")


def _ffmpeg_status() -> dict[str, Any]:
    binary = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not binary:
        return {
            "available": False,
            "binary": None,
            "ffprobe": ffprobe_bin,
            "libx264": False,
            "aac": False,
            "detail": "ffmpeg is not on PATH. Spoken walkthroughs and uploads require ffmpeg to build compact MP4s.",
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
            "available": bool(has_x264),
            "binary": binary,
            "ffprobe": ffprobe_bin,
            "libx264": has_x264,
            "aac": has_aac,
            "detail": f"{version_line} (libx264: {'yes' if has_x264 else 'no'}, aac: {'yes' if has_aac else 'no'})",
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "available": False,
            "binary": binary,
            "ffprobe": ffprobe_bin,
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
        "max_input_tokens": 200_000,
    }


def probe_media(path: Path, *, count_frames: bool = False) -> dict[str, Any]:
    """Inspect a media file with ffprobe. Handles headerless WebM durations gracefully."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return {
            "has_video": True,
            "has_audio": False,
            "duration_sec": None,
            "width": None,
            "height": None,
            "size_bytes": path.stat().st_size if path.exists() else 0,
            "nb_frames": None,
        }

    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration,size:stream=codec_type,codec_name,width,height,duration,nb_read_frames",
        "-of",
        "json",
    ]
    if count_frames:
        cmd.insert(-2, "-count_frames")
    cmd.append(str(path))

    run = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=30)
    if run.returncode != 0:
        raise VideoProcessingError(
            f"Could not read media file ({ (run.stderr or 'invalid or unsupported container').strip()[:200] })."
        )

    try:
        data = json.loads(run.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise VideoProcessingError("ffprobe returned unreadable metadata.") from exc

    streams = data.get("streams") or []
    fmt = data.get("format") or {}

    has_video = False
    has_audio = False
    width: int | None = None
    height: int | None = None
    nb_frames: int | None = None
    stream_durations: list[float] = []

    for stream in streams:
        ctype = stream.get("codec_type")
        if ctype == "video" and not has_video:
            has_video = True
            if stream.get("width") is not None:
                width = int(stream["width"])
            if stream.get("height") is not None:
                height = int(stream["height"])
            if stream.get("nb_read_frames") is not None:
                try:
                    nb_frames = int(stream["nb_read_frames"])
                except (TypeError, ValueError):
                    nb_frames = None
        elif ctype == "audio":
            has_audio = True
        s_dur = stream.get("duration")
        if s_dur not in (None, "N/A", ""):
            try:
                val = float(s_dur)
                if val > 0:
                    stream_durations.append(val)
            except (TypeError, ValueError):
                pass

    duration_sec: float | None = None
    fmt_dur = fmt.get("duration")
    if fmt_dur not in (None, "N/A", ""):
        try:
            val = float(fmt_dur)
            if val > 0:
                duration_sec = val
        except (TypeError, ValueError):
            duration_sec = None
    if duration_sec is None and stream_durations:
        duration_sec = max(stream_durations)

    size_bytes = path.stat().st_size if path.exists() else 0
    return {
        "has_video": has_video,
        "has_audio": has_audio,
        "duration_sec": duration_sec,
        "width": width,
        "height": height,
        "size_bytes": size_bytes,
        "nb_frames": nb_frames,
    }


def _parse_intervals(
    stderr: str,
    start_re: re.Pattern[str],
    end_re: re.Pattern[str],
    total_duration: float,
) -> list[tuple[float, float]]:
    intervals: list[tuple[float, float]] = []
    open_start: float | None = None
    for line in stderr.splitlines():
        m_start = start_re.search(line)
        if m_start:
            open_start = max(0.0, float(m_start.group(1)))
            continue
        m_end = end_re.search(line)
        if m_end and open_start is not None:
            end_val = min(total_duration, max(open_start, float(m_end.group(1))))
            if end_val - open_start > 0.05:
                intervals.append((open_start, end_val))
            open_start = None
    if open_start is not None and total_duration - open_start > 0.05:
        intervals.append((open_start, total_duration))
    return intervals


def _merge_intervals(
    intervals: list[tuple[float, float]], *, gap_tolerance: float = 0.0
) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted((max(0.0, s), max(s, e)) for s, e in intervals if e > s)
    if not ordered:
        return []
    merged: list[tuple[float, float]] = [ordered[0]]
    for s, e in ordered[1:]:
        prev_s, prev_e = merged[-1]
        if s <= prev_e + gap_tolerance:
            merged[-1] = (prev_s, max(prev_e, e))
        else:
            merged.append((s, e))
    return merged


def _intersect_intervals(
    a_list: list[tuple[float, float]],
    b_list: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    i = 0
    j = 0
    a_sorted = _merge_intervals(a_list)
    b_sorted = _merge_intervals(b_list)
    while i < len(a_sorted) and j < len(b_sorted):
        s = max(a_sorted[i][0], b_sorted[j][0])
        e = min(a_sorted[i][1], b_sorted[j][1])
        if e > s:
            out.append((s, e))
        if a_sorted[i][1] < b_sorted[j][1]:
            i += 1
        else:
            j += 1
    return out


def _subtract_intervals(
    total_duration: float,
    drops: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    merged_drops = _merge_intervals(drops, gap_tolerance=0.02)
    keeps: list[tuple[float, float]] = []
    cursor = 0.0
    for ds, de in merged_drops:
        ds_clamped = max(0.0, min(total_duration, ds))
        de_clamped = max(ds_clamped, min(total_duration, de))
        if ds_clamped - cursor >= 0.12:
            keeps.append((cursor, ds_clamped))
        cursor = max(cursor, de_clamped)
    if total_duration - cursor >= 0.12:
        keeps.append((cursor, total_duration))
    return keeps


def compute_keep_intervals(
    *,
    duration_sec: float,
    has_audio: bool,
    silence_intervals: list[tuple[float, float]],
    freeze_intervals: list[tuple[float, float]],
    aggressive: bool = False,
) -> list[tuple[float, float]]:
    """Compute A/V-synchronized active intervals keeping 100% of spoken explanation."""
    if duration_sec <= 1.2:
        return [(0.0, max(0.1, duration_sec))]

    drops: list[tuple[float, float]] = []
    pad = 0.12 if aggressive else 0.16
    min_dead = 0.40 if aggressive else 0.55

    if has_audio:
        silences = _merge_intervals(silence_intervals)
        # 1. Trim leading silence before the inventor starts speaking
        if silences and silences[0][0] <= 0.18 and (silences[0][1] - silences[0][0]) >= 0.35:
            lead_end = max(0.0, silences[0][1] - pad)
            if lead_end > 0.10:
                drops.append((0.0, lead_end))
        # 2. Trim trailing silence after the inventor finishes speaking
        if silences and silences[-1][1] >= duration_sec - 0.18 and (silences[-1][1] - silences[-1][0]) >= 0.35:
            trail_start = min(duration_sec, silences[-1][0] + pad)
            if duration_sec - trail_start > 0.10:
                drops.append((trail_start, duration_sec))
        # 3. Trim mid-take stretches where NEITHER voice NOR view/pointer changes
        dead_stretches = _intersect_intervals(silences, freeze_intervals)
        for s, e in dead_stretches:
            if (e - s) >= min_dead:
                ds = s + pad
                de = e - pad
                if de - ds >= 0.15:
                    drops.append((ds, de))
        # 4. In aggressive over-budget mode, also cap long pure-silence pauses
        if aggressive:
            for s, e in silences:
                if (e - s) >= 0.90:
                    ds = s + 0.20
                    de = e - 0.20
                    if de - ds >= 0.20:
                        drops.append((ds, de))
    else:
        # Silent clip: keep brief holds on each drawn view, trim long frozen pauses
        hold_sec = 0.20 if aggressive else 0.30
        min_freeze = 0.55 if aggressive else 0.80
        for s, e in _merge_intervals(freeze_intervals):
            if (e - s) >= min_freeze:
                ds = s + hold_sec
                de = e - 0.05
                if de - ds >= 0.15:
                    drops.append((ds, de))

    keeps = _subtract_intervals(duration_sec, drops)
    keeps = _merge_intervals(keeps, gap_tolerance=0.22)

    # Cap segment count so filter_complex stays fast and compact on very long clips
    while len(keeps) > 36:
        best_idx = min(
            range(len(keeps) - 1),
            key=lambda idx: keeps[idx + 1][0] - keeps[idx][1],
        )
        merged_seg = (keeps[best_idx][0], keeps[best_idx + 1][1])
        keeps = keeps[:best_idx] + [merged_seg] + keeps[best_idx + 2 :]

    total_kept = sum(e - s for s, e in keeps)
    if not keeps or total_kept < 0.35:
        return [(0.0, min(duration_sec, max(0.5, duration_sec)))]
    return [(round(s, 3), round(e, 3)) for s, e in keeps if e - s >= 0.10]


def partition_keep_intervals(
    intervals: list[tuple[float, float]],
    num_parts: int,
) -> list[list[tuple[float, float]]]:
    """Partition keep intervals into num_parts balanced segments, splitting at silence pauses whenever possible."""
    if num_parts <= 1 or not intervals:
        return [list(intervals)]

    total_kept = sum(e - s for s, e in intervals)
    if total_kept <= 0:
        return [list(intervals)]

    target_dur = total_kept / float(num_parts)

    flattened: list[tuple[float, float]] = []
    for s, e in intervals:
        dur = e - s
        if dur > target_dur * 1.35:
            n_sub = max(2, int(round(dur / target_dur)))
            sub_step = dur / float(n_sub)
            cur = s
            for _ in range(n_sub - 1):
                nxt = cur + sub_step
                flattened.append((round(cur, 3), round(nxt, 3)))
                cur = nxt
            flattened.append((round(cur, 3), round(e, 3)))
        else:
            flattened.append((round(s, 3), round(e, 3)))

    parts: list[list[tuple[float, float]]] = []
    current_part: list[tuple[float, float]] = []
    current_dur = 0.0

    for idx, (s, e) in enumerate(flattened):
        dur = e - s
        remaining_items = len(flattened) - idx
        remaining_parts = num_parts - len(parts)

        if current_part and (remaining_parts > 1):
            if current_dur + dur * 0.5 > target_dur or remaining_items <= remaining_parts - 1:
                parts.append(current_part)
                current_part = []
                current_dur = 0.0

        current_part.append((s, e))
        current_dur += dur

    if current_part:
        parts.append(current_part)

    # If we produced fewer parts than requested, split the longest part(s)
    while len(parts) < num_parts:
        longest_idx = max(range(len(parts)), key=lambda i: sum(e - s for s, e in parts[i]))
        longest = parts[longest_idx]
        if len(longest) > 1:
            mid = len(longest) // 2
            parts = parts[:longest_idx] + [longest[:mid], longest[mid:]] + parts[longest_idx + 1 :]
        elif len(longest) == 1 and longest[0][1] - longest[0][0] > 1.0:
            s, e = longest[0]
            mid_t = round(s + (e - s) / 2.0, 3)
            parts = parts[:longest_idx] + [[(s, mid_t)], [(mid_t, e)]] + parts[longest_idx + 1 :]
        else:
            break

    return parts


def _detect_silence_and_freeze(
    ffmpeg_bin: str,
    raw_path: Path,
    *,
    probed_duration: float | None,
    has_audio: bool,
    aggressive: bool = False,
) -> tuple[float, list[tuple[float, float]], list[tuple[float, float]]]:
    freeze_dur = "0.35" if aggressive else "0.50"
    silence_dur = "0.35" if aggressive else "0.50"
    silence_db = "-33dB" if aggressive else "-36dB"

    cmd = [
        ffmpeg_bin,
        "-hide_banner",
        "-i",
        str(raw_path),
        "-vf",
        f"scale='min(480,iw)':-2,freezedetect=n=-50dB:d={freeze_dur}",
    ]
    if has_audio:
        cmd.extend(["-af", f"silencedetect=noise={silence_db}:d={silence_dur}"])
    else:
        cmd.append("-an")
    cmd.extend(["-f", "null", "-"])

    run = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=120)
    stderr = run.stderr or ""

    decoded_duration = probed_duration or 0.0
    for m in _TIME_PROGRESS_RE.finditer(stderr):
        hh, mm, ss = int(m.group(1)), int(m.group(2)), float(m.group(3))
        t_val = hh * 3600.0 + mm * 60.0 + ss
        if t_val > decoded_duration:
            decoded_duration = t_val

    if decoded_duration <= 0.0:
        decoded_duration = 1.0

    silences = (
        _parse_intervals(stderr, _SILENCE_START_RE, _SILENCE_END_RE, decoded_duration)
        if has_audio
        else []
    )
    freezes = _parse_intervals(stderr, _FREEZE_START_RE, _FREEZE_END_RE, decoded_duration)
    return decoded_duration, silences, freezes


def _encode_trimmed_mp4(
    ffmpeg_bin: str,
    raw_path: Path,
    output_mp4_path: Path,
    *,
    keep_intervals: list[tuple[float, float]],
    has_audio: bool,
    has_aac: bool,
    aggressive: bool = False,
) -> None:
    max_dim = 640 if aggressive else 854
    target_fps = "1.5" if aggressive else "4"
    crf = "31" if aggressive else "28"
    decimate = "mpdecimate=hi=64*12:lo=64*5:frac=0.20" if aggressive else "mpdecimate=hi=64*5:lo=64*2:frac=0.01"
    scale_chain = (
        f"scale=w='min({max_dim},iw)':h='min({max_dim},ih)':force_original_aspect_ratio=decrease,"
        "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    )
    include_audio = bool(has_audio and has_aac)

    v_parts: list[str] = []
    a_parts: list[str] = []
    concat_inputs: list[str] = []

    for idx, (start_s, end_s) in enumerate(keep_intervals):
        v_parts.append(f"[0:v]trim=start={start_s:.3f}:end={end_s:.3f},setpts=PTS-STARTPTS[v{idx}]")
        if include_audio:
            a_parts.append(f"[0:a]atrim=start={start_s:.3f}:end={end_s:.3f},asetpts=PTS-STARTPTS[a{idx}]")
            concat_inputs.append(f"[v{idx}][a{idx}]")
        else:
            concat_inputs.append(f"[v{idx}]")

    n_seg = len(keep_intervals)
    if n_seg == 1:
        filter_parts = list(v_parts)
        filter_parts.append(f"[v0]{scale_chain},fps={target_fps},{decimate}[vout]")
        if include_audio:
            filter_parts.extend(a_parts)
            filter_parts.append("[a0]aresample=async=1:first_pts=0[aout]")
    else:
        filter_parts = v_parts + a_parts
        if include_audio:
            filter_parts.append(f"{''.join(concat_inputs)}concat=n={n_seg}:v=1:a=1[vcat][acat]")
            filter_parts.append(f"[vcat]{scale_chain},fps={target_fps},{decimate}[vout]")
            filter_parts.append("[acat]aresample=async=1:first_pts=0[aout]")
        else:
            filter_parts.append(f"{''.join(concat_inputs)}concat=n={n_seg}:v=1:a=0[vcat]")
            filter_parts.append(f"[vcat]{scale_chain},fps={target_fps},{decimate}[vout]")

    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(raw_path),
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        "[vout]",
    ]
    if include_audio:
        cmd.extend(["-map", "[aout]"])
    else:
        cmd.append("-an")

    cmd.extend(
        [
            "-fps_mode",
            "vfr",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            crf,
            "-pix_fmt",
            "yuv420p",
        ]
    )
    if include_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "48k" if aggressive else "64k", "-ac", "1", "-ar", "22050"])
    cmd.extend(["-movflags", "+faststart", str(output_mp4_path)])

    run = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=180)
    if run.returncode == 0 and output_mp4_path.exists() and output_mp4_path.stat().st_size > 0:
        return

    # Fallback: single-pass full-clip encode if exotic input timestamps tripped segment trim
    fallback_cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(raw_path),
        "-vf",
        f"{scale_chain},fps={target_fps},{decimate}",
        "-fps_mode",
        "vfr",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        crf,
        "-pix_fmt",
        "yuv420p",
    ]
    if include_audio:
        fallback_cmd.extend(["-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "22050"])
    else:
        fallback_cmd.append("-an")
    fallback_cmd.extend(["-movflags", "+faststart", str(output_mp4_path)])

    fb_run = subprocess.run(fallback_cmd, check=False, capture_output=True, text=True, timeout=180)
    if fb_run.returncode != 0 or not output_mp4_path.exists() or output_mp4_path.stat().st_size == 0:
        err_msg = (fb_run.stderr or run.stderr or "ffmpeg failed to produce MP4").strip()
        raise VideoProcessingError(f"ffmpeg conversion failed: {err_msg[:260]}")


def process_idea_video_parts(
    raw_path: Path,
    output_part_paths: list[Path],
    *,
    aggressive: bool = False,
) -> list[dict[str, Any]]:
    """Convert any walkthrough/upload clip and split into multiple silence+stillness-trimmed MP4 parts."""
    status = _ffmpeg_status()
    if not status["available"] or not status["binary"]:
        raise VideoProcessingError(status["detail"])
    if not raw_path.exists() or raw_path.stat().st_size == 0:
        raise VideoProcessingError("Uploaded or recorded video file is empty.")
    if not output_part_paths:
        raise ValueError("output_part_paths must not be empty.")

    raw_probe = probe_media(raw_path, count_frames=False)
    if not raw_probe["has_video"]:
        raise VideoProcessingError(
            "File has no video track. Draw on the sketch sheet and record an explanation, or upload a video file."
        )

    num_parts = len(output_part_paths)
    raw_duration, silences, freezes = _detect_silence_and_freeze(
        status["binary"],
        raw_path,
        probed_duration=raw_probe["duration_sec"],
        has_audio=bool(raw_probe["has_audio"]),
        aggressive=aggressive,
    )

    keep_intervals = compute_keep_intervals(
        duration_sec=raw_duration,
        has_audio=bool(raw_probe["has_audio"]),
        silence_intervals=silences,
        freeze_intervals=freezes,
        aggressive=aggressive,
    )

    grouped_intervals = partition_keep_intervals(keep_intervals, num_parts)
    results: list[dict[str, Any]] = []

    for idx, part_path in enumerate(output_part_paths):
        part_path.parent.mkdir(parents=True, exist_ok=True)
        part_intervals = grouped_intervals[idx] if idx < len(grouped_intervals) else keep_intervals
        _encode_trimmed_mp4(
            status["binary"],
            raw_path,
            part_path,
            keep_intervals=part_intervals,
            has_audio=bool(raw_probe["has_audio"]),
            has_aac=bool(status["aac"]),
            aggressive=aggressive,
        )

        cut_probe = probe_media(part_path, count_frames=True)
        part_duration = cut_probe["duration_sec"] or sum(e - s for s, e in part_intervals)
        results.append(
            {
                "part_index": idx + 1,
                "part_count": num_parts,
                "path": str(part_path),
                "raw_duration_sec": round(raw_duration, 2),
                "edited_duration_sec": round(part_duration, 2),
                "raw_bytes": raw_probe["size_bytes"],
                "edited_bytes": cut_probe["size_bytes"],
                "width": cut_probe["width"],
                "height": cut_probe["height"],
                "has_audio": bool(raw_probe["has_audio"] and status["aac"]),
                "kept_frames": cut_probe["nb_frames"],
                "segments_kept": len(part_intervals),
                "aggressive": aggressive,
            }
        )

    return results


def process_idea_video(
    raw_path: Path,
    output_mp4_path: Path,
    *,
    aggressive: bool = False,
) -> dict[str, Any]:
    """Convert any walkthrough/upload clip into a single compact, silence+stillness-trimmed MP4."""
    parts = process_idea_video_parts(raw_path, [output_mp4_path], aggressive=aggressive)
    out = dict(parts[0])
    out["trimmed_sec"] = max(0.0, round(out["raw_duration_sec"] - out["edited_duration_sec"], 2))
    return out
