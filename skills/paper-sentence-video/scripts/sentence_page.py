"""Paper panels for a single, spoken sentence in one setting."""

import math
import os
import random
import re
import shutil
import subprocess
from functools import cache, lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
INK = "#263933"
GREEN = "#286353"
ORANGE = "#a55231"
MUTED = "#54675b"
PAPER = (250, 245, 227)
LEFT, RIGHT = 82, W - 82


@cache
def font_source(role):
    families = {
        "cn": ("Noto Sans SC", "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei"),
        "title": ("Noto Serif SC", "Songti SC", "Noto Serif CJK SC", "SimSun"),
        "en": ("DM Sans", "Avenir Next", "DejaVu Sans", "Arial", "Liberation Sans"),
    }[role]
    env = os.getenv("PAPER_SENTENCE_FONT_" + role.upper())
    if env:
        if not Path(env).is_file():
            raise ValueError(f"指定字体文件不存在: {env}")
        return env, 0
    if shutil.which("fc-match"):
        for family in families:
            spec = family + (":style=Bold" if role == "en" else ":charset=6c34")
            hit = subprocess.run(
                ["fc-match", "-f", "%{file}\t%{index}\t%{family}", spec],
                check=False,
                capture_output=True,
                text=True,
            )
            fields = hit.stdout.split("\t")
            if (
                len(fields) == 3
                and family.casefold() in fields[2].casefold()
                and Path(fields[0]).is_file()
            ):
                return fields[0], int(fields[1] or 0) & 0xFFFF
    # Windows and some macOS installations do not provide fontconfig.
    portable = {
        "en": ("Arial Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"),
        "cn": (
            "PingFang.ttc",
            "NotoSansCJK-Regular.ttc",
            "msyh.ttc",
            "STHeiti Medium.ttc",
        ),
        "title": ("Songti.ttc", "NotoSerifCJK-Regular.ttc", "simsun.ttc"),
    }[role]
    roots = (
        Path("/System/Library/Fonts"),
        Path("/System/Library/Fonts/Supplemental"),
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
        Path("/usr/share/fonts/opentype/noto"),
        Path("/usr/share/fonts/truetype/dejavu"),
    )
    for directory in roots:
        for name in portable:
            path = directory / name
            if path.is_file():
                return str(path), 0
    if role == "title":
        return font_source("cn")
    raise RuntimeError(
        f"请安装支持该语言的字体，或设置 PAPER_SENTENCE_FONT_{role.upper()} 为字体路径。"
    )


@lru_cache(maxsize=500)
def font(role, size):
    path, index = font_source(role)
    return ImageFont.truetype(path, size, index=index)


def paper(size, rgb):
    w, h = size
    rng = random.Random(888)
    swatch = Image.new("RGB", (128, 128))
    pixels = []
    for _ in range(128 * 128):
        n = round(rng.gauss(0, 1.4))
        pixels.append(tuple(min(255, max(0, c + n)) for c in rgb))
    swatch.putdata(pixels)
    tiled = Image.new("RGB", (w, h), rgb)
    for y in range(0, h, 128):
        for x in range(0, w, 128):
            tiled.paste(swatch, (x, y))
    return tiled.convert("RGBA")


def torn(y, phase):
    return [
        (
            x,
            round(
                y
                + 3.8 * math.sin(x / 105 + phase)
                + 2.1 * math.sin(x / 27 + phase)
                + 1.5 * math.sin(x / 14)
            ),
        )
        for x in range(-6, W + 12, 6)
    ]


def rows_for(value, face, width):
    # CJK may break at character boundaries; preserve every English word.
    tokens = re.findall(r"[a-zA-Z0-9]+(?:[’'\-][a-zA-Z0-9]+)*|\s+|.", value)
    rows, line = [], ""
    for token in tokens:
        if token.isspace() and not line:
            continue
        if line and face.getlength(line + token) > width:
            if token in "，。！？、,.!?":
                line += token
                continue
            rows.append(line.rstrip())
            line = token.lstrip()
        else:
            line += token
    if line.strip():
        rows.append(line.rstrip())
    return rows


def fit(value, family, start, width, height):
    for size in range(start, 29, -2):
        face = font(family, size)
        rows = rows_for(value, face, width)
        line_height = int(size * 1.29)
        if (
            all(face.getlength(row) <= width + 1 for row in rows)
            and len(rows) * line_height <= height
        ):
            return face, rows, line_height
    raise ValueError(f"画面空间不足，需检查文字长度：{value}")


def paragraph(d, value, family, size, y, height, color, width=RIGHT - LEFT):
    face, rows, step = fit(value, family, size, width, height)
    for row in rows:
        d.text((LEFT, y), row, font=face, fill=color, anchor="lt")
        y += step
    return y


@lru_cache(maxsize=1)
def stationery():
    sheet = paper((W, H), PAPER)
    mask = Image.new("L", sheet.size)
    md = ImageDraw.Draw(mask)
    top_edge = torn(345, 0.73)
    bottom_edge = torn(1250, 2.61)
    md.polygon([(0, 0), (W, 0), *reversed(top_edge)], fill=255)
    md.polygon([*bottom_edge, (W, H), (0, H)], fill=255)
    sheet.putalpha(mask)
    d = ImageDraw.Draw(sheet)
    d.line(top_edge, fill="#b8ab91", width=3)
    d.line(bottom_edge, fill="#b6a78b", width=3)
    d.line((LEFT, 137, RIGHT, 137), fill="#c9bfaa", width=2)
    return sheet


class SentencePage:
    def __init__(self, lesson):
        self.lesson = lesson

    def frame(self, stage):
        lesson = self.lesson
        image = stationery().copy()
        d = ImageDraw.Draw(image)
        raw_unit = lesson["unit"]
        match = re.fullmatch(r"Unit\s*(\d+)", raw_unit, re.IGNORECASE)
        unit = f"第 {match[1]} 单元" if match else "专有名词"
        d.text((LEFT, 73), "纸艺情境口语", font=font("cn", 37), fill=GREEN, anchor="lt")
        d.text((RIGHT, 78), unit, font=font("cn", 30), fill=MUTED, anchor="rt")
        scene_title = lesson["scene"]["sceneLabel"]
        if stage in ("prompt", "recall"):
            # Director-provided titles must never introduce a printed answer.
            if re.search(r"[a-zA-Z]", scene_title):
                scene_title = "回到刚才的场景"
            if re.search(r"[a-zA-Z]", lesson["prompt_zh"]):
                raise ValueError("独立复述提示含英文，需要改成中文场景提问")
        paragraph(d, scene_title, "title", 75, 190, 122, INK)
        cue = "听同学怎么说"
        if stage == "setup":
            cue = "看看发生了什么"
        elif stage == "response":
            cue = "听懂这句话"
        elif stage == "guide" or stage.startswith("chunk"):
            cue = "听一小段，跟着说"
        elif stage in ("prompt", "recall"):
            cue = "轮到你说"
        elif stage == "check":
            cue = "听原句，自己核对"
        y = 1325
        d.rounded_rectangle((LEFT, y + 4, LEFT + 12, y + 45), radius=5, fill=ORANGE)
        d.text((LEFT + 31, y), cue, font=font("cn", 39), fill=GREEN, anchor="lt")
        if stage == "setup":
            paragraph(d, lesson["setup_zh"], "cn", 58, 1455, 357, INK)
        elif stage in ("prompt", "recall"):
            paragraph(d, lesson["prompt_zh"], "title", 72, 1453, 357, INK)
        elif stage.startswith("chunk"):
            ix = int(stage[5:])
            # One printed strip per meaning group, in its original order.
            chunks = lesson["chunks"]
            for size in range(77, 29, -2):
                face = font("en", size)
                lines = [rows_for(text, face, RIGHT - LEFT) for text in chunks]
                step = int(size * 1.26)
                if sum(map(len, lines)) * step + (len(lines) - 1) * 16 <= 380 and all(
                    face.getlength(line) <= RIGHT - LEFT + 1
                    for block in lines
                    for line in block
                ):
                    break
            else:
                raise ValueError("意群过长，无法完整排版")
            block_y = 1442
            for index, block in enumerate(lines):
                for line in block:
                    d.text(
                        (LEFT, block_y),
                        line,
                        font=face,
                        anchor="lt",
                        fill=ORANGE if index == ix else MUTED,
                    )
                    block_y += step
                block_y += 16
        else:
            # Prefer the same meaningful pauses when the complete sentence fits
            # on two or three lines. User-specified wording stays exact.
            chunks = lesson["chunks"]
            sentence = lesson["sentence"]
            start_y = 1436
            grouped = False
            if " ".join(chunks) == sentence and 1 < len(chunks) <= 3:
                for size in range(85, 60, -2):
                    face = font("en", size)
                    step = int(size * 1.26)
                    if len(chunks) * step <= 282 and all(
                        face.getlength(t) <= RIGHT - LEFT for t in chunks
                    ):
                        end_y = start_y
                        for chunk in chunks:
                            d.text(
                                (LEFT, end_y), chunk, font=face, fill=INK, anchor="lt"
                            )
                            end_y += step
                        grouped = True
                        break
            if not grouped:
                end_y = paragraph(d, sentence, "en", 85, start_y, 282, INK)
            paragraph(
                d, lesson["translation"], "cn", 43, max(end_y + 15, 1630), 159, GREEN
            )
        return image
