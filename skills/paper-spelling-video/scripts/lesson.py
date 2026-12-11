"""Textbook lookup and model-authored spelling lessons. No media or account calls on lookup."""

import difflib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
BEATS = ("intro", "discover", "story1", "story2", "memory", "prompt", "check")
CHOICES = {
    "setting": ["park", "river", "classroom", "town", "home", "mountain"],
    "prop": ["bin", "river", "book", "sign", "box", "flag", "tree", "lamp"],
    "item": ["scrap", "water", "card", "leaf", "star", "letter", "ball"],
    "action": ["collect", "join", "unfold", "move", "sort", "point"],
}


def obj(fields):
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


def schema(entry):
    string = {"type": "string"}
    return obj(
        {
            "sense": {"type": "string", "enum": entry["meaning"].split("；")},
            "focusText": string,
            "focusOccurrence": {"type": "integer"},
            "focusLabel": string,
            "parts": {"type": "array", "items": string},
            "beats": obj({name: string for name in BEATS}),
            "scene": obj(
                {
                    **{
                        name: {"type": "string", "enum": values}
                        for name, values in CHOICES.items()
                    },
                    "itemCount": {"type": "integer", "enum": [1, 2, 3]},
                    "sceneLabel": string,
                }
            ),
        }
    )


def normalize(text):
    table = str.maketrans({"’": "'", "‘": "'", "‑": "-", "‐": "-", "…": "..."})
    return " ".join(
        unicodedata.normalize("NFKC", text).translate(table).casefold().split()
    )


def lookup(query):
    entries = json.loads((ASSETS / "textbook.json").read_text())["entries"]
    key = normalize(query)
    for entry in entries:
        if normalize(entry["word"]) == key:
            return entry
    matches = difflib.get_close_matches(
        key, [normalize(x["word"]) for x in entries], n=3, cutoff=0.56
    )
    possible = [x["word"] for x in entries if normalize(x["word"]) in matches]
    raise ValueError(
        "教材词表未收录该写法。"
        + (
            "可能想输入 " + "、".join(possible)
            if possible
            else "请使用 Unit 1–8 或专名表中的完整条目。"
        )
    )


def check(entry, data):
    word = entry["word"]
    if not isinstance(data, dict):
        raise ValueError("教案必须是 JSON 对象")
    for field in ("word", "unit"):
        if field in data and data[field] != entry[field]:
            raise ValueError(f"教案中的 {field} 与教材不符")
    senses = entry["meaning"].split("；")
    if "meaning" in data and data["meaning"] not in [entry["meaning"], *senses]:
        raise ValueError("教案义项不在教材中")
    sense = data.get("sense", senses[0])
    if sense not in senses:
        raise ValueError("请选择教材中的一个义项")
    focus = data.get("focusText")
    if not isinstance(focus, str) or not focus or focus not in word:
        raise ValueError("focusText 必须逐字匹配原词的非空片段")
    positions = [i for i in range(len(word)) if word.startswith(focus, i)]
    occurrence = data.get("focusOccurrence")
    if type(occurrence) is not int or not 1 <= occurrence <= len(positions):
        raise ValueError("focusOccurrence 不对应原词中的位置")
    start = positions[occurrence - 1]
    parts = data.get("parts")
    if not isinstance(parts, list) or (
        parts
        and (
            len(parts) != 2
            or not all(isinstance(x, str) and x for x in parts)
            or "".join(parts) != word
        )
    ):
        raise ValueError("parts 应为空或为两个能精确拼回教材词形的真词")
    beats = data.get("beats")
    if not isinstance(beats, dict) or set(beats) != set(BEATS):
        raise ValueError("七段教学台词缺失")
    # Dictation uses a controlled prompt, so an imaginative screenplay cannot speak a spelling hint.
    beats = dict(beats)
    meaning_cue = sense
    beats["prompt"] = f"请默写出“{meaning_cue}”的英文。"
    for name, line in beats.items():
        if (
            not isinstance(line, str)
            or not line.strip()
            or len(line) > 24
            or re.search(r"[A-Za-z]", line)
        ):
            raise ValueError(f"{name} 需要不含英文字母、最多24字符的中文台词")
    scene = data.get("scene")
    if not isinstance(scene, dict) or any(
        scene.get(k) not in vs for k, vs in CHOICES.items()
    ):
        raise ValueError("场景设定超出纸艺道具目录")
    # Previously authored sheets can be resumed after upgrading from a stage that always used three objects.
    scene = dict(scene)
    if "itemCount" not in scene:
        story = "".join(beats[k] for k in ("discover", "story1", "story2"))
        scene["itemCount"] = (
            3
            if re.search(r"第三|三[个张枚片件颗]", story)
            else (2 if re.search(r"第二|[两二][个张枚片件颗]", story) else 1)
        )
    if type(scene["itemCount"]) is not int or scene["itemCount"] not in (1, 2, 3):
        raise ValueError("itemCount 为 1、2 或 3 件道具")
    for name, value, maxlen in [
        ("sceneLabel", scene.get("sceneLabel"), 12),
        ("focusLabel", data.get("focusLabel"), 35),
    ]:
        if not isinstance(value, str) or not value.strip() or len(value) > maxlen:
            raise ValueError(f"{name} 长度应为 1–{maxlen}")
    return {
        **entry,
        "sourceMeaning": entry["meaning"],
        "meaning": sense,
        "sense": sense,
        "focus": [start, start + len(focus)],
        "focusText": focus,
        "focusOccurrence": occurrence,
        "focusLabel": data["focusLabel"],
        "parts": parts,
        "beats": beats,
        "scene": scene,
    }


def model_prompt(entry, correction=""):
    guide = (ROOT / "references/story-director.md").read_text()
    return (
        guide
        + "\n教材条目\n"
        + json.dumps(entry, ensure_ascii=False)
        + "\nJSON schema\n"
        + json.dumps(schema(entry), ensure_ascii=False)
        + (("\n上次草稿需纠正：" + correction) if correction else "")
    )


def direct(entry):
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError(
            "没有找到 Codex CLI。可由当前 Agent 运行 --director-prompt，按其格式创作后用 --plan 继续。"
        )
    with tempfile.TemporaryDirectory(prefix="paper-lesson-") as directory:
        tmp = Path(directory)
        shape = tmp / "schema.json"
        shape.write_text(json.dumps(schema(entry)))
        result = tmp / "lesson.json"
        args = [
            exe,
            "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "-C",
            str(tmp),
            "--output-schema",
            str(shape),
            "-o",
            str(result),
            "--color",
            "never",
            "-",
        ]
        if os.getenv("PAPER_SPELLING_MODEL"):
            args[2:2] = ["-m", os.environ["PAPER_SPELLING_MODEL"]]
        env = {k: v for k, v in os.environ.items() if not k.startswith("LISTENHUB_")}
        correction = ""
        for attempt in range(2):
            if result.exists():
                result.unlink()
            try:
                run = subprocess.run(
                    args,
                    input=model_prompt(entry, correction),
                    text=True,
                    cwd=tmp,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=150,
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    "Codex 编剧超过 150 秒。可按 --director-prompt 由当前 Agent 接续。"
                ) from exc
            if run.returncode or not result.is_file():
                diagnostic = run.stderr.lower()
                reason = "登录状态、网络或模型配置"
                if "unauthorized" in diagnostic or "401" in diagnostic:
                    reason = "登录状态"
                if "quota" in diagnostic or "usage limit" in diagnostic:
                    reason = "模型配额"
                raise RuntimeError(
                    "Codex CLI 编剧未完成，请检查"
                    + reason
                    + "，或由当前 Agent 使用 --director-prompt、--plan 接续。"
                )
            try:
                return check(entry, json.loads(result.read_text()))
            except (ValueError, KeyError, TypeError) as exc:
                correction = str(exc)
        raise ValueError("编剧输出未通过校验：" + correction)
