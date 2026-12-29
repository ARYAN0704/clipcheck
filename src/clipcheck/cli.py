"""ClipCheck command-line interface.

ClipCheck inspects a video with ffprobe and reports common export problems
before the video is uploaded to a short-form or long-form platform.

The code intentionally uses only Python's standard library. The only external
tools required are ffprobe and, for the optional deep audio check, ffmpeg.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any


@dataclass
class Check:
    """One result in a ClipCheck report."""

    name: str
    status: str  # "pass", "warn", "fail", or "info"
    message: str


@dataclass
class Report:
    """The complete result for one video file."""

    file: str
    platform: str
    checks: list[Check]

    @property
    def summary(self) -> dict[str, int]:
        counts = {"pass": 0, "warn": 0, "fail": 0, "info": 0}
        for check in self.checks:
            counts[check.status] = counts.get(check.status, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "platform": self.platform,
            "summary": self.summary,
            "checks": [asdict(check) for check in self.checks],
        }


SHORT_FORM_PLATFORMS = {"reels", "shorts", "tiktok"}


def parse_rate(value: str | None) -> float | None:
    """Convert an ffprobe frame-rate value such as '30000/1001' to a float."""

    if not value or value == "0/0":
        return None
    try:
        return float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None


def first_stream(probe: dict[str, Any], codec_type: str) -> dict[str, Any] | None:
    """Return the first stream of the requested type, if one exists."""

    for stream in probe.get("streams", []):
        if stream.get("codec_type") == codec_type:
            return stream
    return None


def rotation_degrees(stream: dict[str, Any]) -> int:
    """Read rotation metadata from the places ffprobe commonly reports it."""

    tags = stream.get("tags") or {}
    if tags.get("rotate") is not None:
        try:
            return int(tags["rotate"]) % 360
        except (TypeError, ValueError):
            pass

    for side_data in stream.get("side_data_list") or []:
        if side_data.get("rotation") is not None:
            try:
                return int(side_data["rotation"]) % 360
            except (TypeError, ValueError):
                pass
    return 0


def evaluate_probe(
    path: Path,
    probe: dict[str, Any],
    platform: str = "generic",
    file_size: int | None = None,
) -> Report:
    """Evaluate ffprobe data and return a beginner-friendly report."""

    checks: list[Check] = []
    video = first_stream(probe, "video")
    audio = first_stream(probe, "audio")
    format_info = probe.get("format") or {}

    if video is None:
        checks.append(Check("Video stream", "fail", "No video stream was found."))
        return Report(str(path), platform, checks)

    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    rotation = rotation_degrees(video)
    display_width, display_height = (height, width) if rotation in {90, 270} else (width, height)

    if width and height:
        aspect = display_width / display_height
        checks.append(
            Check(
                "Resolution",
                "info",
                f"{display_width}×{display_height} ({aspect:.3f}:1 display aspect ratio).",
            )
        )

        if platform in SHORT_FORM_PLATFORMS:
            if display_height > display_width:
                checks.append(Check("Orientation", "pass", "Vertical video, as expected for short-form platforms."))
            else:
                checks.append(
                    Check(
                        "Orientation",
                        "fail",
                        "This is not vertical. Reels, Shorts, and TikTok normally need a 9:16 export.",
                    )
                )

            if abs(aspect - (9 / 16)) <= 0.03:
                checks.append(Check("Aspect ratio", "pass", "Close to the recommended 9:16 aspect ratio."))
            else:
                checks.append(
                    Check(
                        "Aspect ratio",
                        "warn",
                        "Not close to 9:16; the platform may crop the video or add bars.",
                    )
                )

            if display_width >= 1080 and display_height >= 1920:
                checks.append(Check("Sharpness", "pass", "At least 1080×1920, a good short-form export size."))
            elif display_width >= 720 and display_height >= 1280:
                checks.append(Check("Sharpness", "warn", "720p-class vertical video. 1080×1920 usually looks sharper."))
            else:
                checks.append(Check("Sharpness", "warn", "Low resolution for a full-screen vertical video."))
        elif platform == "youtube":
            if display_width > display_height:
                checks.append(Check("Orientation", "pass", "Landscape video, as expected for standard YouTube uploads."))
            else:
                checks.append(Check("Orientation", "warn", "Not landscape; this may be better suited to YouTube Shorts."))
    else:
        checks.append(Check("Resolution", "fail", "ffprobe did not report a usable width and height."))

    if rotation:
        checks.append(
            Check(
                "Rotation metadata",
                "warn",
                f"Rotation metadata is {rotation}°. Some editors and platforms may display the video sideways.",
            )
        )

    fps = parse_rate(video.get("avg_frame_rate")) or parse_rate(video.get("r_frame_rate"))
    if fps:
        if 24 <= fps <= 60:
            checks.append(Check("Frame rate", "pass", f"{fps:.2f} fps."))
        else:
            checks.append(Check("Frame rate", "warn", f"{fps:.2f} fps is outside the common 24–60 fps export range."))
    else:
        checks.append(Check("Frame rate", "warn", "Frame rate could not be determined."))

    video_codec = str(video.get("codec_name") or "unknown").lower()
    if video_codec in {"h264", "hevc", "av1", "vp9"}:
        checks.append(Check("Video codec", "pass", video_codec.upper() + "."))
    else:
        checks.append(
            Check(
                "Video codec",
                "warn",
                f"{video_codec} may not be accepted everywhere; H.264 is the safest upload codec.",
            )
        )

    duration_raw = format_info.get("duration") or video.get("duration")
    try:
        duration = float(duration_raw) if duration_raw is not None else None
    except (TypeError, ValueError):
        duration = None

    if duration is not None:
        checks.append(Check("Duration", "info", f"{duration:.1f} seconds."))
        if platform in {"reels", "shorts"} and duration > 180:
            checks.append(
                Check(
                    "Short-form duration",
                    "warn",
                    "Longer than 3 minutes; check the current Reels/Shorts limit before uploading.",
                )
            )
        elif platform == "tiktok" and duration > 600:
            checks.append(Check("Short-form duration", "warn", "Longer than 10 minutes; check the current TikTok limit."))
    else:
        checks.append(Check("Duration", "warn", "Duration could not be determined."))

    if audio is None:
        checks.append(Check("Audio", "warn", "No audio stream was found. This is fine only if the video is meant to be silent."))
    else:
        audio_codec = str(audio.get("codec_name") or "unknown").lower()
        sample_rate = audio.get("sample_rate") or "unknown"
        channels = audio.get("channels") or "unknown"
        status = "pass" if audio_codec in {"aac", "mp3", "opus"} else "warn"
        message = f"{audio_codec.upper()}, {sample_rate} Hz, {channels} channel(s)."
        if status == "warn":
            message += " AAC is usually the safest upload choice."
        checks.append(Check("Audio", status, message))

    size = file_size
    if size is None:
        try:
            size = path.stat().st_size
        except OSError:
            size = None

    if size is not None:
        size_mb = size / (1024 * 1024)
        if size_mb > 500:
            checks.append(Check("File size", "warn", f"{size_mb:.1f} MB is large and may upload or process slowly."))
        else:
            checks.append(Check("File size", "info", f"{size_mb:.1f} MB."))

    return Report(str(path), platform, checks)


def run_ffprobe(path: Path) -> dict[str, Any]:
    """Run ffprobe and return its JSON output as a dictionary."""

    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe was not found. Install FFmpeg, then run ClipCheck again.")

    command = [
        ffprobe,
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        detail = result.stderr.strip() or "ffprobe could not read the file."
        raise RuntimeError(detail)

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("ffprobe returned invalid JSON.") from exc


def deep_audio_checks(path: Path) -> list[Check]:
    """Check loudness and long silent sections with ffmpeg.

    This decodes the audio, so it is optional and may take a while for a long
    video. It reports measurements; it never modifies the input file.
    """

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return [Check("Deep audio check", "warn", "ffmpeg was not found, so loudness and silence were not checked.")]

    command = [
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-af",
        "volumedetect,silencedetect=noise=-45dB:d=2",
        "-f",
        "null",
        "-",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    output = result.stderr

    if result.returncode != 0:
        return [Check("Deep audio check", "warn", "ffmpeg could not analyse the audio stream.")]

    checks: list[Check] = []
    mean_match = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?) dB", output)
    max_match = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?) dB", output)

    if mean_match and max_match:
        mean_volume = float(mean_match.group(1))
        max_volume = float(max_match.group(1))
        if max_volume > -0.5:
            checks.append(
                Check(
                    "Audio loudness",
                    "warn",
                    f"Mean volume {mean_volume:.1f} dB, peak {max_volume:.1f} dB. The peak is very close to clipping.",
                )
            )
        elif mean_volume < -35:
            checks.append(
                Check(
                    "Audio loudness",
                    "warn",
                    f"Mean volume {mean_volume:.1f} dB, peak {max_volume:.1f} dB. The audio may sound too quiet.",
                )
            )
        else:
            checks.append(
                Check(
                    "Audio loudness",
                    "pass",
                    f"Mean volume {mean_volume:.1f} dB, peak {max_volume:.1f} dB.",
                )
            )

    silence_durations = [float(value) for value in re.findall(r"silence_duration:\s*(\d+(?:\.\d+)?)", output)]
    if silence_durations:
        longest = max(silence_durations)
        checks.append(
            Check(
                "Silence",
                "warn",
                f"Found {len(silence_durations)} silent section(s) of at least 2 seconds; longest is {longest:.1f} seconds.",
            )
        )
    else:
        checks.append(Check("Silence", "pass", "No silent section of 2 seconds or longer was detected."))

    return checks


def print_report(report: Report) -> None:
    """Print a human-readable report."""

    icons = {"pass": "✓", "warn": "!", "fail": "✗", "info": "i"}
    print(f"ClipCheck: {report.file}")
    print(f"Platform: {report.platform}")
    print()
    for check in report.checks:
        print(f"[{icons.get(check.status, '?')}] {check.name}: {check.message}")

    summary = report.summary
    print()
    print(
        f"Summary: {summary['pass']} passed, {summary['warn']} warning(s), "
        f"{summary['fail']} failure(s), {summary['info']} info item(s)."
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clipcheck",
        description="Check a video for common export problems before uploading it.",
    )
    parser.add_argument("video", type=Path, help="Path to the video file to inspect")
    parser.add_argument(
        "--platform",
        choices=["generic", "reels", "shorts", "tiktok", "youtube"],
        default="generic",
        help="Platform preset to check against (default: generic)",
    )
    parser.add_argument(
        "--deep",
        action="store_true",
        help="Also decode audio to check loudness and long silent sections",
    )
    parser.add_argument("--json", action="store_true", help="Print the report as JSON")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with status 1 when warnings are found, not only failures",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.video.is_file():
        parser.error(f"video file does not exist: {args.video}")

    try:
        probe = run_ffprobe(args.video)
    except RuntimeError as exc:
        print(f"ClipCheck error: {exc}", file=sys.stderr)
        return 2

    report = evaluate_probe(args.video, probe, platform=args.platform)

    if args.deep and first_stream(probe, "audio") is not None:
        report.checks.extend(deep_audio_checks(args.video))

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print_report(report)

    summary = report.summary
    if summary["fail"] or (args.strict and summary["warn"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
