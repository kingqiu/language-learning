"""Compose a lesson and its audio timing into a vertical MP4 and a frame from that MP4."""

import argparse
import json
import math
import os
import shutil
import subprocess
import tempfile
from itertools import pairwise
from pathlib import Path

from sentence_page import H, SentencePage, W

FPS = 30


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def frame_index(t):
    value = float(t) * FPS
    closest = round(value)
    # narrate.py serialises seconds with six decimals, including frame-aligned 1/30 s boundaries.
    return closest if abs(value - closest) < 0.00005 else math.ceil(value)


def page_sequence(page, timing, folder):
    starts = timing["starts"]
    stages = ["setup", "model", "response", "guide"]
    stages.extend(f"chunk{i}" for i in range(len(page.lesson["chunks"])))
    stages.extend(["prompt", "recall", "check"])
    frames = [frame_index(starts[s]) for s in stages] + [
        frame_index(timing["duration"])
    ]
    if frames[0] != 0 or any(a >= b for a, b in pairwise(frames)):
        raise ValueError(
            "整句课时间线需要依次包含示范、动作、每段跟读、提问、独立复述和核对"
        )
    # Pages start on the first frame at/after each boundary. The unlettered
    # prompt and recall pages allow the same 3D scene to stay in view.
    listing = ["ffconcat version 1.0"]
    for i, stage in enumerate(stages):
        name = f"page-{stage}.png"
        page.frame(stage).save(folder / name, compress_level=2)
        listing.extend(
            [
                f"file {name}",
                "option framerate 30",
                f"duration {(frames[i + 1] - frames[i]) / FPS:.9f}",
            ]
        )
    listing.extend([f"file {name}", "option framerate 30"])
    path = folder / "paper.ffconcat"
    path.write_text("\n".join(listing) + "\n", encoding="utf-8")
    return path


def run(cmd):
    subprocess.run([str(item) for item in cmd], check=True)


def checked_media(path):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration",
        "-of",
        "json",
        str(path),
    ]
    return json.loads(subprocess.check_output(cmd))


def compose(args):
    lesson = read_json(args.lesson)
    timing = read_json(args.timing)
    out, poster = args.out.resolve(), args.poster.resolve()
    base, audio = args.base.resolve(), args.audio.resolve()
    if len({out, poster, base, audio}) != 4:
        raise ValueError("输入和输出路径必须互不相同")
    if not all(shutil.which(cmd) for cmd in ("ffmpeg", "ffprobe")):
        raise RuntimeError("需要 ffmpeg 和 ffprobe")
    for p in (base, audio):
        if not p.is_file():
            raise FileNotFoundError(p)
    duration = float(timing["duration"])
    seconds = f"{duration:.6f}"
    page = SentencePage(lesson)
    out.parent.mkdir(exist_ok=True, parents=True)
    poster.parent.mkdir(exist_ok=True, parents=True)
    with (
        tempfile.TemporaryDirectory(prefix=".compose-", dir=out.parent) as temp,
        tempfile.TemporaryDirectory(prefix=".poster-", dir=poster.parent) as images,
    ):
        work = Path(temp)
        seq = page_sequence(page, timing, work)
        movie = work / "complete.mp4"
        jpg = Path(images) / "poster.jpg"
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            base,
            "-i",
            audio,
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            seq,
        ]
        graph = [
            f"[0:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,tpad=stop_mode=clone:stop_duration={seconds},trim=duration={seconds},setpts=PTS-STARTPTS[scene]",
            "[2:v]fps=30,format=rgba[paper]",
            "[scene][paper]overlay=0:0:eof_action=repeat,format=yuv420p[finished]",
        ]
        cmd += [
            "-filter_complex_threads",
            "2",
            "-filter_complex",
            ";".join(graph),
            "-map",
            "[finished]",
            "-map",
            "1:a:0",
            "-af",
            f"apad,atrim=duration={seconds}",
            "-c:v",
            "libx264",
            "-crf",
            "19",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-ar",
            "48000",
            "-t",
            seconds,
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-movflags",
            "+faststart",
            movie,
        ]
        run(cmd)
        info = checked_media(movie)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        if (
            (v["width"], v["height"], v["codec_name"]) != (W, H, "h264")
            or not any(s["codec_type"] == "audio" for s in info["streams"])
            or abs(float(info["format"]["duration"]) - duration) > 0.065
        ):
            raise RuntimeError("导出的画幅、编码、音轨或片长与课程不符")
        starts = timing["starts"]
        t = (float(starts["model"]) + float(starts["response"])) / 2
        run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{t:.6f}",
                "-i",
                movie,
                "-frames:v",
                "1",
                "-q:v",
                "2",
                jpg,
            ]
        )
        os.replace(movie, out)
        os.replace(jpg, poster)
    print(
        json.dumps(
            {
                "video": str(out),
                "poster": str(poster),
                "duration": float(info["format"]["duration"]),
                "size": [W, H],
            },
            ensure_ascii=False,
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("lesson", "timing", "base", "audio", "out", "poster"):
        parser.add_argument("--" + name, type=Path, required=True)
    compose(parser.parse_args())


if __name__ == "__main__":
    main()
