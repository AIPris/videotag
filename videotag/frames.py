"""Cut still frames out of a video with ffmpeg (handles HEVC and rotation metadata)."""
import math
import shutil
import subprocess
from pathlib import Path

from .sampling import Sampling

QUALITY = ["-q:v", "2"]
# Generous bounds, so that a clip that makes ffmpeg hang cannot stall an unattended run: cutting the longest home video
# takes minutes, probing one a moment. A cut that is stopped is a failure the analysis records for that video.
CUT_TIMEOUT_SECONDS = 2 * 3600
PROBE_TIMEOUT_SECONDS = 120


def _cut(ffmpeg: str, before_input: list[str], video: Path, after_input: list[str], out_dir: Path) -> None:
    try:
        subprocess.run([ffmpeg, "-v", "error", *before_input, "-i", str(video), *after_input, *QUALITY,
                        str(out_dir / "f%04d.jpg")], check=True, capture_output=True, timeout=CUT_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"ffmpeg did not finish within {CUT_TIMEOUT_SECONDS // 60} minutes and was stopped") from None


def _seconds_long(video: Path) -> float | None:
    """How long the video is according to ffprobe (which ships with ffmpeg), or None when that cannot be told."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        return None
    try:
        probed = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                capture_output=True, text=True, timeout=PROBE_TIMEOUT_SECONDS)
        if probed.returncode:
            return None
        return float(probed.stdout.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def sample_frames(video: Path, out_dir: Path, sampling: Sampling) -> list[Path]:
    """Frames named f0001.jpg, f0002.jpg ... in video order; `sampling.times` says where each one sits.

    A uniform rule is one ffmpeg call. A slowing rule is two: the first seconds at the fast rate, which makes exactly the
    frames the uniform call would make, then the rest of the clip at the slow rate. A clip that ends inside the first
    seconds needs only the first call, so it is cut exactly as under the uniform rule.
    """
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("ffmpeg was not found on PATH")
    if sampling.uniform:
        _cut(ffmpeg, [], video, ["-vf", f"fps={sampling.fps}"], out_dir)
        return sorted(out_dir.glob("f*.jpg"))
    _cut(ffmpeg, [], video, ["-t", str(sampling.head_seconds), "-vf", f"fps={sampling.fps}"], out_dir)
    head = sorted(out_dir.glob("f*.jpg"))
    if len(head) >= sampling.head_frames:  # the clip goes on
        try:
            _cut(ffmpeg, ["-ss", str(sampling.head_seconds)], video,
                 ["-vf", f"fps={sampling.tail_fps}", "-start_number", str(len(head) + 1)], out_dir)
        except subprocess.CalledProcessError:
            # ffmpeg fails, rather than writing nothing, when no frame lies past the cut. That is a clip that ends right
            # there. Only a successful probe of the boundary can establish that; an unknown or invalid duration cannot.
            # A failure that wrote tail frames is always real: keeping it would cache a truncated result.
            length = _seconds_long(video)
            at_end = length is not None and math.isfinite(length) and 0 < length <= sampling.head_seconds + 1
            if len(sorted(out_dir.glob("f*.jpg"))) > len(head) or not at_end:
                raise
    return sorted(out_dir.glob("f*.jpg"))
