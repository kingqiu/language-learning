"""Paper page, spelling cards and unlabelled dictation art for any lesson."""

from functools import lru_cache
from pathlib import Path
import math
import os
import random
import re
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
INK, TEAL, RUST = "#24453c", "#116579", "#994721"
PAPER = (247, 240, 220)
STAGES = ("intro", "discover", "story1", "story2", "memory", "prompt", "check")
HEADINGS = {
    "intro": "翻开故事",
    "discover": "看场景，听读音",
    "story1": "故事里的第一条线索",
    "story2": "接下来的线索",
    "memory": "记住这个拼法",
    "prompt": "轮到你默写",
    "check": "翻开答案，自查拼写",
}


@lru_cache(maxsize=None)
def font_source(role):
    families = {
        "cn": ("Noto Sans SC", "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei"),
        "title": ("Noto Serif SC", "Songti SC", "Noto Serif CJK SC", "SimSun"),
        "en": ("DM Sans", "DejaVu Sans", "Arial", "Liberation Sans"),
    }[role]
    env = os.getenv("PAPER_SPELLING_FONT_" + role.upper())
    if env:
        if not Path(env).is_file():
            raise ValueError(f"指定字体文件不存在: {env}")
        return env, 0
    if shutil.which("fc-match"):
        for family in families:
            spec = family + (":style=Bold" if role == "en" else ":charset=6c34")
            hit = subprocess.run(
                ["fc-match", "-f", "%{file}\t%{index}\t%{family}", spec],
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
        f"请安装支持该语言的字体，或设置 PAPER_SPELLING_FONT_{role.upper()} 为字体路径。"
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


@lru_cache(maxsize=32)
def stock(w, h, kind):
    palette = {
        "cream": (255, 249, 230),
        "teal": (219, 235, 218),
        "rust": (246, 221, 191),
    }
    face = paper((w, h), palette[kind])
    mask = Image.new("L", (w, h))
    md = ImageDraw.Draw(mask)
    outline = [
        (2, 12),
        (15, 2),
        (w - 25, 2),
        (w - 3, 19),
        (w - 3, h - 16),
        (w - 18, h - 3),
        (14, h - 3),
        (2, h - 14),
    ]
    md.polygon(outline, fill=255)
    face.putalpha(mask)
    d = ImageDraw.Draw(face)
    d.line(outline + [outline[0]], fill="#b3a78a", width=3)
    d.line([(10, 11), (17, 7), (w - 25, 7)], fill="#fffcf2", width=3)
    d.line([(w - 25, 3), (w - 24, 20), (w - 4, 20)], fill="#cabda1", width=2)
    return face


def card(im, x, y, w, h, kind="cream"):
    face = stock(w, h, kind)
    shade = Image.new("RGBA", face.size, "#8e856f")
    shade.putalpha(face.getchannel("A").point(lambda a: round(a * 0.43)))
    pos = (round(x - w / 2), round(y - h / 2))
    im.alpha_composite(shade, (pos[0] + 3, pos[1] + 8))
    im.alpha_composite(face, pos)


def rows_for(text, f, max_width, prefer_words):
    rows = []
    start = 0
    while start < len(text):
        n = start + 1
        while n <= len(text) and f.getlength(text[start:n]) <= max_width:
            n += 1
        end = max(start + 1, n - 1)
        if end < len(text) and prefer_words:
            # Preserve source indexes for colouring, including spaces and punctuation.
            if text[end].isspace():
                pass
            else:
                breaks = [
                    i + 1
                    for i in range(start, end)
                    if text[i].isspace() or text[i] in "-–"
                ]
                if breaks:
                    end = breaks[-1]
        visible = end
        while visible > start and text[visible - 1].isspace():
            visible -= 1
        rows.append((start, visible))
        start = end
        while start < len(text) and text[start].isspace():
            start += 1
    return rows


@lru_cache(maxsize=500)
def arrange(text, role, width, height, maximum, minimum):
    # Use one large line where possible. Long names and phrases may wrap at word boundaries.
    for size in range(maximum, minimum - 1, -2):
        f = font(role, size)
        if f.getlength(text) <= width and size * 1.22 <= height:
            return f, [(0, len(text))]
    for size in range(min(maximum, round(height / 0.99)), 15, -2):
        f = font(role, size)
        rows = rows_for(text, f, width, role == "en")
        if rows and len(rows) * size * 1.23 <= height:
            return f, rows
    raise ValueError(f"文字过长，排版区域不足: {text[:60]}")


def write_box(
    im,
    text,
    box,
    role="cn",
    maximum=52,
    minimum=31,
    color=INK,
    focus=None,
    align="center",
):
    x, y, w, h = box
    text = str(text).strip()
    if not text:
        return
    d = ImageDraw.Draw(im)
    f, rows = arrange(text, role, w, h, maximum, minimum)
    lh = f.size * 1.23
    for i, (a, b) in enumerate(rows):
        line = text[a:b]
        width = f.getlength(line)
        left = x if align == "left" else x + (w - width) / 2
        base = y + h / 2 + (i - (len(rows) - 1) / 2) * lh
        d.text((left, base), line, font=f, fill=color, anchor="lm", stroke_width=0)
        if not focus:
            continue
        lo = max(a, focus[0])
        hi = min(b, focus[1])
        if hi <= lo:
            continue
        # Use the whole shaped line for both inks, clipping rather than spacing letters individually.
        x0 = round(left + f.getlength(text[a:lo]))
        x1 = round(left + f.getlength(text[a:hi]))
        if hi == b:
            x1 += 2
        if x1 <= x0:
            continue
        top = math.floor(base - lh * 0.7)
        band = Image.new("RGBA", (x1 - x0, math.ceil(lh * 1.45)))
        ImageDraw.Draw(band).text(
            (left - x0, base - top), line, font=f, fill=RUST, anchor="lm"
        )
        im.alpha_composite(band, (x0, top))
        for k in range(lo, hi):
            p = left + f.getlength(text[a:k])
            q = left + f.getlength(text[a : k + 1])
            if q - p > 4:
                d.rounded_rectangle(
                    (
                        int(p) + 1,
                        round(base + f.size * 0.50),
                        int(q) - 2,
                        round(base + f.size * 0.54) + 1,
                    ),
                    radius=2,
                    fill=RUST,
                )


def unit_zh(value):
    value = str(value)
    m = re.fullmatch(r"unit\s*(\d+)", value.strip(), re.I)
    if m:
        return f"第{m[1]}单元"
    if value.casefold().strip() == "proper nouns":
        return "专有名词"
    return value if value and not re.search("[A-Za-z]", value) else "词汇练习"


@lru_cache(maxsize=8)
def page_frame(unit):
    im = paper((W, H), PAPER)
    mask = Image.new("L", im.size)
    d = ImageDraw.Draw(mask)
    d.polygon([(0, 0), (W, 0), *reversed(torn(340, 0.3))], fill=255)
    d.polygon([*torn(1265, 1.2), (W, H), (0, H)], fill=255)
    im.putalpha(mask)
    d = ImageDraw.Draw(im)
    for y, phase, c in (
        (338, 0.3, "#a49e83"),
        (1268, 1.2, "#bdb195"),
        (1273, 1.2, "#fff9e9"),
    ):
        d.line(torn(y, phase), fill=c, width=3)
    d.polygon(
        [
            (74, 88),
            (103, 80),
            (126, 90),
            (150, 80),
            (150, 113),
            (126, 123),
            (103, 113),
            (74, 122),
        ],
        fill="#34685e",
    )
    d.line([(103, 84), (103, 112)], fill="#e5dfbf", width=3)
    d.line([(126, 92), (126, 120)], fill="#e5dfbf", width=3)
    write_box(im, "英语拼写", (174, 70, 215, 66), maximum=39, align="left")
    d.line((381, 83, 381, 120), fill="#a49b80", width=2)
    write_box(im, unit, (408, 72, 260, 62), maximum=37, align="left")
    write_box(im, "纸上拼写课", (789, 66, 230, 74), "title", 39)
    d.line((70, 169, 1009, 169), fill="#b6aa8e", width=2)
    d.line((70, 1823, 1009, 1823), fill="#c7bea6", width=2)
    for k, c in enumerate(("#899a80", "#c59e69", "#52877c")):
        x = 75 + 18 * k
        s = 6 if k != 1 else -6
        d.polygon(
            [(x, 1862), (x + 17, 1862 - s), (x + 17, 1883 - s), (x, 1883)], fill=c
        )
    return im


@lru_cache(maxsize=1)
def blank_map():
    im = paper((W, 935), (226, 226, 191))
    d = ImageDraw.Draw(im)
    for cx, cy, rx, ry in (
        (90, 200, 68, 80),
        (718, 60, 80, 62),
        (835, 803, 110, 77),
        (180, 892, 95, 74),
    ):
        for j in range(13):
            pts = []
            for i in range(141):
                t = i * 2 * math.pi / 140
                mult = 1 + 0.07 * math.sin(3 * t + 0.3) + 0.055 * math.cos(4 * t)
                pts.append(
                    (
                        cx + (rx + j * 17) * mult * math.cos(t),
                        cy + (ry + j * 15) * mult * math.sin(t),
                    )
                )
            d.line(pts, fill="#bdc3a1", width=2)
    path = [
        (round(W * 0.51 + 99 * math.sin(y / 155) + 66 * math.sin(y / 290 + 0.95)), y)
        for y in range(-6, 942, 3)
    ]
    d.line(path, fill="#84b6ab", width=18)
    d.line(path, fill="#66a49e", width=10)
    for x in (172, 580, 902):
        d.line((x, 0, x + 4, 935), fill="#eae8ca", width=3)
    for x, y in ((149, 128), (845, 250), (341, 660), (922, 725), (581, 445)):
        for i, h in enumerate((15, 23, 13)):
            xx = x + i * 12
            d.polygon([(xx, y), (xx + 6, y - h), (xx + 12, y)], fill="#82997b")
    return im


class LessonPage:
    def __init__(self, lesson):
        self.lesson = lesson
        self.word = lesson["word"]
        self.meaning = lesson["meaning"]
        self.focus = tuple(lesson["focus"])
        self.parts = lesson.get("parts") or []
        self.frame = page_frame(unit_zh(lesson.get("unit", "")))
        self.beats = lesson["beats"]

    def page(self, stage, reveal=0):
        im = self.frame.copy()
        word = self.word
        meaning = self.meaning
        if stage == "prompt":
            # Cover the entire decoded scene, including any printed letters in a supplied base.
            cover = Image.new("RGBA", (W, H), (247, 240, 220, 255))
            cover.alpha_composite(blank_map(), (0, 335))
            cover.alpha_composite(im)
            im = cover
        heading = HEADINGS[stage]
        if stage == "intro" and self.lesson.get("scene", {}).get("sceneLabel"):
            heading = self.lesson["scene"]["sceneLabel"]
        write_box(im, heading, (68, 186, 945, 136), "title", 76, 42, align="left")
        card(im, 540, 1494, 904, 278)
        if stage == "intro":
            write_box(im, "准备纸和笔", (130, 1380, 820, 137), "title", 78)
            write_box(
                im,
                "看完故事，把听到的英语写下来",
                (117, 1510, 846, 90),
                maximum=38,
                color=TEAL,
            )
        elif stage == "prompt":
            write_box(im, "听读音，在纸上写下来", (141, 1377, 798, 105), "title", 61)
            ImageDraw.Draw(im).line((211, 1525, 869, 1525), fill="#a4a28b", width=3)
            write_box(
                im, "写完再核对", (182, 1546, 716, 65), maximum=33, color="#647568"
            )
        elif stage in ("story1", "story2") and self.parts:
            number = 1 if stage == "story1" else 2
            if number == 1:
                write_box(
                    im, self.parts[0], (121, 1369, 838, 167), "en", 115, 59, color=TEAL
                )
            else:
                write_box(
                    im, self.parts[0], (126, 1388, 366, 132), "en", 92, 46, color=TEAL
                )
                write_box(im, "+", (485, 1388, 110, 132), "en", 55, color="#74866f")
                write_box(
                    im, self.parts[1], (589, 1388, 365, 132), "en", 92, 46, color=RUST
                )
            write_box(
                im,
                "先读第一个词块" if number == 1 else "按顺序读出两个词块",
                (125, 1521, 830, 80),
                maximum=37,
                color=INK,
            )
        else:
            mark = (self.focus[0], self.focus[0] + reveal) if reveal else None
            write_box(
                im, word, (124, 1367, 832, 171), "en", 119, 57, color=TEAL, focus=mark
            )
            hint = (
                self.lesson["focusLabel"] if stage in ("memory", "check") else meaning
            )
            if stage == "check" and re.fullmatch(r"[A-Za-z]+", word):
                ending = word[-2:]
                if (
                    ending.lower() in {"sh", "ch", "th", "ck", "ng"}
                    and self.focus[1] <= len(word) - 2
                    and ending.casefold() not in hint.casefold()
                ):
                    hint = f"{hint} · 词尾 {ending}"
            write_box(im, hint, (125, 1534, 830, 79), maximum=39, minimum=26, color=INK)
        # An independent, generic prompt prevents authored hints, Latin transliterations and word-shaped blanks from leaking the answer.
        foot = "需要更多时间，可以按暂停。" if stage == "prompt" else self.beats[stage]
        write_box(im, foot, (73, 1658, 934, 143), maximum=43, minimum=33)
        tag = {
            "intro": "准备",
            "discover": "听词",
            "story1": "观察",
            "story2": "观察",
            "memory": "记忆",
            "prompt": "默写",
            "check": "自查",
        }[stage]
        write_box(
            im, tag, (148, 1833, 150, 70), maximum=31, color="#526c5f", align="left"
        )
        return im

    def sprite(self, text, kind, mark=False):
        maxw = 540 if len(text) > 14 else 420
        w = max(
            88 if len(text) == 1 else 122,
            min(maxw, round(font("en", 55).getlength(text)) + 54),
        )
        h = 125 if len(text) > 18 else 96
        if text in ("-", "‐", "‑", "–"):
            w, h = 88, 63
        im = Image.new("RGBA", (w + 12, h + 14))
        card(im, w / 2 + 4, h / 2 + 2, w, h, kind)
        write_box(
            im,
            text,
            (15, 8, w - 25, h - 18),
            "en",
            57,
            28,
            color=TEAL if kind == "teal" else RUST,
            focus=self.focus if mark else None,
        )
        return im
