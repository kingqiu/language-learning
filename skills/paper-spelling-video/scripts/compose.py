#!/usr/bin/env python3
"""Compose a lesson and its audio timing into a vertical MP4 and a frame from that MP4."""

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from lesson_page import LessonPage, STAGES, W, H

FPS = 30


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check_inputs(lesson, timing):
    word = lesson["word"]
    lo, hi = lesson["focus"]
    if not isinstance(word, str) or not word.strip() or not 0 <= lo < hi <= len(word):
        raise ValueError("word 或 focus 的字形区间无效")
    if len(lesson.get("parts") or []) not in (0, 2):
        raise ValueError("parts 应为空或包含两个实际构词成分")
    for key in ("focusLabel", "meaning"):
        if not isinstance(lesson[key], str) or not lesson[key].strip():
            raise ValueError(f"需要非空 {key}")
    times = [float(timing["starts"][s]) for s in STAGES]
    if (
        not all(math.isfinite(x) for x in times)
        or times[0] < 0
        or any(a >= b for a, b in zip(times, times[1:]))
    ):
        raise ValueError("各学习阶段开始时间必须依次递增")
    start, end = float(timing["silence"]["start"]), float(timing["silence"]["end"])
    if not times[5] <= start < end <= times[6] + 0.001 or not times[6] < float(
        timing["duration"]
    ):
        raise ValueError("默写静音须位于 prompt 开始和 check 揭晓之间")


def frame_index(t):
    value = float(t) * FPS
    closest = round(value)
    # narrate.py serialises seconds with six decimals, including frame-aligned 1/30 s boundaries.
    return closest if abs(value - closest) < 0.00005 else math.ceil(value)


def page_sequence(page, timing, folder):
    starts = timing["starts"]
    lo, hi = page.focus
    # Round forward to the first displayed frame; the answer can never appear before the check cue.
    changes = {
        frame_index(starts[s]): (s, hi - lo if s == "check" else 0) for s in STAGES
    }
    changes[0] = ("intro", 0)
    letter_positions = [
        i for i in range(lo, hi) if page.word[i].isascii() and page.word[i].isalpha()
    ]
    cues = [
        s
        for s in timing.get("segments", [])
        if s["stage"] == "memory" and s.get("role") == "focus"
    ]
    for cue, pos in zip(cues, letter_positions):
        idx = frame_index(cue["start"])
        if frame_index(starts["memory"]) <= idx < frame_index(starts["prompt"]):
            changes[idx] = ("memory", pos - lo + 1)
    # Some targets are spaces, punctuation or a case change with no individual letter cue.
    if not cues:
        changes[frame_index(starts["memory"])] = ("memory", hi - lo)
    frames = sorted(changes)
    nframes = frame_index(timing["duration"])
    listing = ["ffconcat version 1.0"]
    last = None
    for j, k in enumerate(frames):
        nxt = frames[j + 1] if j + 1 < len(frames) else nframes
        if nxt <= k:
            continue
        stage, n = changes[k]
        last = f"page-{j}.png"
        page.page(stage, n).save(folder / last, compress_level=2)
        listing.extend(
            [f"file {last}", "option framerate 30", f"duration {(nxt - k) / FPS:.9f}"]
        )
    listing.extend([f"file {last}", "option framerate 30"])
    dst = folder / "pages.ffconcat"
    dst.write_text("\n".join(listing) + "\n", encoding="utf-8")
    return dst


def sprite_nodes(page, timing, folder):
    starts = timing["starts"]
    word = page.word
    lo, hi = page.focus
    focus = word[lo:hi]
    first, second, memory, prompt = (
        float(starts[k]) for k in ("story1", "story2", "memory", "prompt")
    )
    scene = page.lesson.get("scene", {})
    action = scene.get("action")
    prop = scene.get("prop")
    nodes = []

    def pin(text, ink, start, end, route, mark=False):
        # Each label follows a small number of screen-space waypoints. Fractions belong to
        # this spoken stage so labels stay with the model even when the voice changes speed.
        path = folder / f"sprite-{len(nodes)}.png"
        page.sprite(text, ink, mark).save(path)

        def axis(j):
            expr = f"{route[0][j]:.2f}"
            for before, after in zip(route, route[1:]):
                speed = (after[0] - before[0]) * (end - start)
                if speed <= 0:
                    continue
                onset = start + before[0] * (end - start)
                u = f"clip((t-{onset:.6f})/{speed:.6f},0,1)"
                delta = after[j] - before[j]
                expr += f"+({delta:.2f})*({u})*({u})*(3-2*({u}))"
            return expr

        nodes.append((path, f"({axis(1)})-w/2", f"({axis(2)})-h/2", start, end))

    # Coordinates are for the stage's fixed 1080x1920 portrait frame. A label sits just
    # above its physical object or receptacle, leaving the child's reaching hand visible.
    target = {
        "bin": (785, 795),
        "box": (776, 838),
        "book": (765, 809),
        "flag": (732, 724),
        "tree": (728, 717),
        "sign": (752, 773),
        "lamp": (738, 721),
        "river": (702, 830),
    }.get(prop, (710, 797))
    tx, ty = target
    collect = action == "collect" or (action == "sort" and prop == "bin")

    def trail(i, stop, dest=None):
        x, y = dest or target
        if collect:
            origin = (425 if i == 0 else 546, 1025)
            return [
                (0, *origin),
                (0.26, *origin),
                (0.39, origin[0] - 10, 944),
                (0.57, origin[0] + 8, 922),
                (0.74, (origin[0] + x) / 2, y - 54),
                (stop, x, y),
            ]
        start_x = 421 + i * 99
        return [(0, start_x, 926), (0.42, start_x + 56, 875), (stop, x, y)]

    if page.parts:
        for i, (start, end) in enumerate(((first, second), (second, memory))):
            pin(page.parts[i], ("teal", "rust")[i], start, end, trail(i, 0.88))
    elif len(focus) > 1 and focus[0].isalpha() and len(set(focus)) == 1:
        glyph = focus[0]
        # The first keeps its place. A new, independent tile arrives beside it on the next pickup.
        count = len(focus)
        gap = min(93, 360 / max(1, count - 1))
        left = tx - (count - 1) * gap / 2
        pin(glyph, "teal", first, second, trail(0, 0.91, (left, ty)))
        pin(glyph, "teal", second, memory, [(0, left, ty)])
        for i in range(1, count):
            begin = second + (i - 1) / (count - 1) * (memory - second)
            finish = second + i / (count - 1) * (memory - second)
            pin(glyph, "teal", begin, finish, trail(1, 0.88, (left + i * gap, ty)))
            if finish < memory:
                pin(glyph, "teal", finish, memory, [(0, left + i * gap, ty)])
    elif focus in ("-", "‐", "‑", "–") and word[:lo].strip() and word[hi:].strip():
        left_word = word[:lo].split()[-1]
        right_word = word[hi:].split()[0]
        # The two faces approach. A freestanding short connector drops into their seam.
        left_w = page.sprite(left_word, "teal").width
        right_w = page.sprite(right_word, "teal").width
        mid = max(305, min(720, 554 + (left_w - right_w) / 2))
        cy = 864
        lx = mid - 43 - left_w / 2
        rx = mid + 43 + right_w / 2
        pin(left_word, "teal", first, second, [(0, lx - 42, cy + 64), (0.53, lx, cy)])
        pin(right_word, "teal", first, second, [(0, rx + 42, cy + 64), (0.53, rx, cy)])
        bridge = first + (second - first) * 0.30
        pin(
            focus,
            "rust",
            bridge,
            second,
            [(0, mid, cy - 122), (0.48, mid, cy + 3), (0.63, mid, cy)],
        )
        pin(word, "teal", second, memory, [(0, 572, cy), (0.60, tx - 96, ty)], True)
    else:
        fragment = focus if focus.strip() else word
        pin(fragment, "teal", first, second, trail(0, 0.89), not focus.strip())
        pin(word, "teal", second, memory, trail(1, 0.89), True)
    pin(
        word,
        "teal",
        memory,
        prompt,
        [(0, tx - 52, ty - 28), (0.18, tx - 110, ty - 52)],
        True,
    )
    return nodes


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
    check_inputs(lesson, timing)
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
    page = LessonPage(lesson)
    out.parent.mkdir(exist_ok=True, parents=True)
    poster.parent.mkdir(exist_ok=True, parents=True)
    with (
        tempfile.TemporaryDirectory(prefix=".compose-", dir=out.parent) as temp,
        tempfile.TemporaryDirectory(prefix=".poster-", dir=poster.parent) as images,
    ):
        work = Path(temp)
        seq = page_sequence(page, timing, work)
        sprites = sprite_nodes(page, timing, work)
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
        for sprite, *_ in sprites:
            cmd += ["-framerate", str(FPS), "-i", sprite]
        # Letter cards are below the page layer so the opaque recall page always covers the full model.
        graph = [
            f"[0:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,tpad=stop_mode=clone:stop_duration={seconds},trim=duration={seconds},setpts=PTS-STARTPTS[scene]"
        ]
        previous = "scene"
        for i, (_, x, y, start, end) in enumerate(sprites):
            graph.append(
                f"[{previous}][{i + 3}:v]overlay=x='{x}':y='{y}':enable='gte(t,{start:.6f})*lt(t,{end:.6f})':eof_action=repeat[s{i}]"
            )
            previous = f"s{i}"
        graph += [
            "[2:v]fps=30,format=rgba[paper]",
            f"[{previous}][paper]overlay=0:0:eof_action=repeat,format=yuv420p[finished]",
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
        t = float(starts["memory"]) + 0.60 * (
            float(starts["prompt"]) - float(starts["memory"])
        )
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
