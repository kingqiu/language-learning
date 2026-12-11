"""Verify the exported picture, speech and independent speaking time."""

import array
import json
import math
from pathlib import Path
import re
import subprocess
import sys

RATE = 16000


def inspect(video, timing):
    video = Path(video)
    media = json.loads(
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
    picture = next((s for s in media["streams"] if s["codec_type"] == "video"), {})
    sound = next((s for s in media["streams"] if s["codec_type"] == "audio"), {})
    if (
        picture.get("codec_name"),
        picture.get("width"),
        picture.get("height"),
        picture.get("avg_frame_rate"),
        sound.get("codec_name"),
    ) != ("h264", 1080, 1920, "30/1", "aac"):
        raise ValueError("成片需要 1080×1920、30 fps 的 H.264 画面和 AAC 声音")
    duration = float(media["format"]["duration"])
    frames = int(picture["nb_frames"])
    if (
        not math.isfinite(duration)
        or abs(duration - timing["duration"]) > 0.08
        or abs(frames - 30 * timing["duration"]) > 1.01
    ):
        raise ValueError("成片时长、帧数或配音时间线不一致")

    starts = timing["starts"]
    segments = timing["segments"]
    chunks = [s for s in segments if s["role"] == "chunk"]
    ordered = [
        "setup",
        "model",
        "response",
        "guide",
        *(s["stage"] for s in chunks),
        "prompt",
        "recall",
        "check",
        "end",
    ]
    times = [float(starts[stage]) for stage in ordered]
    if (
        not chunks
        or times[0] != 0
        or any(not lo < hi for lo, hi in zip(times, times[1:]))
        or abs(times[-1] - duration) > 0.08
    ):
        raise ValueError("示范、跟读、独立复述或自查时间顺序异常")
    model = [s for s in segments if s["stage"] == "model" and s["role"] == "sentence"]
    check = [s for s in segments if s["stage"] == "check" and s["role"] == "sentence"]
    if (
        len(model) != 1
        or len(check) != 1
        or model[0]["text"] != check[0]["text"]
        or not model[0]["lang"].startswith("en")
        or not check[0]["lang"].startswith("en")
        or model[0]["end"] > starts["response"] + 0.001
    ):
        raise ValueError("需要在示范与自查环节完整朗读同一句英语")
    questions = [s for s in segments if s["stage"] == "prompt"]
    if (
        len(questions) != 1
        or questions[0]["lang"] != "zh-CN"
        or re.search(r"[A-Za-z]", questions[0]["text"])
    ):
        raise ValueError("独立复述前需使用中文情境提问")
    pauses = timing["echo_pauses"]
    if len(pauses) != len(chunks):
        raise ValueError("分段跟读缺少等待窗口")
    for chunk, pause in zip(chunks, pauses):
        if (
            pause["stage"] != chunk["stage"]
            or pause["start"] < chunk["end"] - 0.001
            or pause["end"] - pause["start"] < 1.999
            or pause["end"] > starts["prompt"] + 0.001
        ):
            raise ValueError("分段跟读等待窗口异常")
    lo, hi = timing["silence"]["start"], timing["silence"]["end"]
    if (
        abs(lo - starts["recall"]) > 0.001
        or abs(hi - starts["check"]) > 0.001
        or hi - lo < 7.999
    ):
        raise ValueError("独立复述需要在中文提问结束后保留至少八秒")
    for s in segments:
        if not 0 <= s["start"] < s["end"] <= duration + 0.001:
            raise ValueError("配音片段越界")
        if (
            s["lang"].startswith("en")
            and s["start"] < hi
            and s["end"] > starts["prompt"]
        ):
            raise ValueError("中文提问到揭晓之间含有英文提示")

    decoded = array.array("f")
    decoded.frombytes(
        subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(video),
                "-map",
                "0:a:0",
                "-ar",
                str(RATE),
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ]
        )
    )
    if sys.byteorder != "little":
        decoded.byteswap()
    if abs(len(decoded) / RATE - duration) > 0.1:
        raise ValueError("成片音轨未覆盖完整课程")

    def span(start, end):
        return decoded[round(start * RATE) : round(end * RATE)]

    for s in segments:
        values = span(s["start"], s["end"])
        if not values or math.sqrt(sum(x * x for x in values) / len(values)) < 0.003:
            raise ValueError("成片缺少可听的配音片段 " + s["stage"])
    peaks = []
    for pause in [*pauses, timing["silence"]]:
        values = span(pause["start"] + 0.025, pause["end"] - 0.025)
        peak = max(map(abs, values), default=1)
        if peak > 0.002:
            raise ValueError("成片跟读或独立复述的留白中出现声音")
        peaks.append(round(peak, 6))
    return {
        "dimensions": [1080, 1920],
        "fps": 30,
        "frames": frames,
        "duration": duration,
        "model_sentence": model[0]["text"],
        "echo_pauses": len(pauses),
        "silence": {
            "start": lo,
            "end": hi,
            "seconds": round(hi - lo, 3),
            "peak": peaks[-1],
        },
        "bytes": video.stat().st_size,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            inspect(sys.argv[1], json.loads(Path(sys.argv[2]).read_text())),
            ensure_ascii=False,
            indent=2,
        )
    )
