"""Check the delivered MP4, including the book-closed interval, after AAC encoding."""

import array
import json
import math
from pathlib import Path
import subprocess
import sys


def inspect(video, timing):
    video = Path(video)
    fmt = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(video),
            ]
        )
    )
    picture = next((s for s in fmt["streams"] if s["codec_type"] == "video"), {})
    sound = next((s for s in fmt["streams"] if s["codec_type"] == "audio"), {})
    if (
        picture.get("codec_name"),
        picture.get("width"),
        picture.get("height"),
        picture.get("r_frame_rate"),
        sound.get("codec_name"),
    ) != ("h264", 1080, 1920, "30/1", "aac"):
        raise ValueError("成片缺少预期的 1080×1920 / 30 fps H.264 画面或 AAC 声音")
    duration = float(fmt["format"]["duration"])
    if not 0 < duration <= 60.05 or abs(duration - timing["duration"]) > 0.08:
        raise ValueError("成片长度和实测配音时间线不符")
    frame_count = int(picture["nb_frames"])
    if abs(frame_count - 30 * timing["duration"]) > 1.01:
        raise ValueError("画面帧数异常")
    start, end = (float(timing["silence"][k]) for k in ("start", "end"))
    if (
        abs(end - timing["starts"]["check"]) > 0.04
        or not 9.9 <= end - start <= 10.1
        or not 0 < timing["starts"]["prompt"] < start < end < duration
    ):
        raise ValueError("默写等待或揭晓时刻异常")
    samples = array.array("f")
    samples.frombytes(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(video),
                "-map",
                "0:a:0",
                "-ar",
                "16000",
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ]
        )
    )
    if sys.byteorder != "little":
        samples.byteswap()

    def rms(values):
        return math.sqrt(sum(x * x for x in values) / max(1, len(values)))

    pause = samples[round((start + 0.025) * 16000) : round((end - 0.025) * 16000)]
    if (
        not pause
        or max(map(abs, pause)) > 0.002
        or rms(samples[: int(start * 16000)]) < 0.003
    ):
        raise ValueError("默写阶段有明显声音，或教学段缺少可听音轨")
    return {
        "dimensions": [1080, 1920],
        "fps": 30,
        "frames": frame_count,
        "duration": duration,
        "silence": {"start": start, "end": end, "seconds": round(end - start, 3)},
        "bytes": video.stat().st_size,
    }
