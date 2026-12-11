"""Textbook lookup and model-authored spoken sentence lessons. No media or account calls on lookup."""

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


def schema(entry):
    string = {"type": "string"}
    return obj({
        "sense": {"type": "string", "enum": entry["meaning"].split("；")},
        "sentence": string, "translation": string,
        "chunks": {"type": "array", "items": string},
        "setup_zh": string, "intent_zh": string, "prompt_zh": string,
        "scene": obj({
            **{k: {"type": "string", "enum": vs} for k, vs in CHOICES.items()},
            "itemCount": {"type": "integer", "enum": [1, 2, 3]},
            "sceneLabel": string,
        }),
    })


def tokens(text):
    return re.findall(r"[a-z0-9]+(?:['-][a-z0-9]+)*", normalize(text))


IRREGULAR = {
    "go": ("went", "gone", "goes"), "do": ("did", "done", "does"),
    "get": ("got", "gotten"), "have": ("has", "had"), "eat": ("ate", "eaten"),
    "drink": ("drank", "drunk"), "feel": ("felt",), "grow": ("grew", "grown"),
    "make": ("made",), "lie": ("lay", "lain", "lying"), "catch": ("caught",),
    "sweep": ("swept",), "person": ("people",),
}


def inflections(base):
    """Recognise common textbook forms without treating substrings as words."""
    stem = base[:-1] if base.endswith("e") else base
    forms = {base, *IRREGULAR.get(base, ())}
    forms.update((base + "s", stem + "ed", stem + "ing", stem + "er", stem + "est"))
    if base.endswith(("s", "sh", "ch", "x", "o")):
        forms.add(base + "es")
    if re.search("[^aeiou]y$", base):
        forms.update(base[:-1] + suffix for suffix in ("ies", "ied", "ier", "iest"))
    if base in {"plan", "get", "put", "bin", "run"}:
        forms.update(base + base[-1] + suffix for suffix in ("ed", "ing"))
    return forms


def uses_target(entry, sentence):
    word = entry["word"]
    canonical = tokens(word)
    spoken = tokens(sentence)
    if entry["unit"] == "Proper nouns":
        # The article may begin a sentence. Preserve the spelling of proper names.
        literal = re.escape(word).replace(r"\ ", r"\s+")
        if word.startswith("the "):
            literal = "[Tt]" + literal[1:]
        return bool(re.search(r"(?<!\w)" + literal + r"(?!\w)", sentence.replace("’", "'")))
    if word == "more ... than":
        return any(w == "more" and "than" in spoken[i + 1:] for i, w in enumerate(spoken))
    if word.endswith((".", "!", "?")):
        return spoken == canonical
    first = inflections(canonical[0])
    for i, token in enumerate(spoken):
        if token not in first:
            continue
        tail = spoken[i + 1:i + len(canonical)]
        if tail == canonical[1:]:
            return True
        if len(canonical) > 1 and tail and tail[:-1] == canonical[1:-1] and tail[-1] in inflections(canonical[-1]):
            return True
        if word in {"warm up", "turn off", "put up"} and canonical[1] in spoken[i + 2:]:
            return True
    return False


def validate_sentence(entry, sentence):
    if not isinstance(sentence, str) or not tokens(sentence) or "\n" in sentence:
        raise ValueError("目标句需要一条完整的英文口语句子")
    if len(tokens(sentence)) == 1 and tokens(entry["word"]) == tokens(sentence):
        raise ValueError("需要含目标词的一句完整表达，单念本课词条还不能练习整句")
    # A classmate may refer to Mr. Lee or Mrs. Brown in a single sentence.
    body = re.sub(r"\b(Mr|Mrs|Ms|Dr|St)\.", r"\1", sentence, flags=re.I)
    if re.search(r"[\u3400-\u9fff]", sentence) or re.search(r"[!?.]\s+[A-Z]", body):
        raise ValueError("请提供一句英文，不含中文翻译或第二句")
    if not uses_target(entry, sentence):
        raise ValueError(f"请核对目标句是否用到了教材条目 {entry['word']}，并检查专名大小写")


def chinese(value, field):
    if (not isinstance(value, str) or not re.search(r"[\u3400-\u9fff]", value)
            or re.search(r"[A-Za-z\n]", value)):
        raise ValueError(f"{field} 需要自然的中文，不含英文或换行")
    return value.strip()


def check(entry, data, supplied=None):
    if not isinstance(data, dict):
        raise ValueError("教案必须为 JSON 对象")
    senses = entry["meaning"].split("；")
    sense = data.get("sense")
    source = "provided" if supplied is not None else "original"
    for field, expected in (("word", entry["word"]), ("unit", entry["unit"]), ("source", source)):
        if field in data and data[field] != expected:
            raise ValueError(f"教案的 {field} 与输入不一致")
    if sense not in senses or data.get("meaning", sense) not in (sense, entry["meaning"]):
        raise ValueError("请选择教材列出的一个义项")
    sentence = data.get("sentence")
    if supplied is not None and sentence != supplied:
        raise ValueError("指定原句的措辞、大小写和标点须逐字保留")
    validate_sentence(entry, sentence)
    chunks = data.get("chunks")
    if (not isinstance(chunks, list) or not chunks
            or not all(isinstance(chunk, str) and chunk.strip() == chunk and chunk for chunk in chunks)
            or " ".join(chunks) != " ".join(sentence.split())):
        raise ValueError("意群依序连起来须精确还原整句，保留大小写与标点")
    lines = {key: chinese(data.get(key), key) for key in ("translation", "setup_zh", "intent_zh", "prompt_zh")}
    if re.sub(r"\W", "", lines["translation"]) in re.sub(r"\W", "", lines["prompt_zh"]):
        raise ValueError("练习提问请描述角色的处境，留给孩子自己组织英语")
    scene = data.get("scene")
    if not isinstance(scene, dict) or any(scene.get(key) not in options for key, options in CHOICES.items()):
        raise ValueError("场景设定超出纸艺道具目录")
    if type(scene.get("itemCount")) is not int or scene["itemCount"] not in (1, 2, 3):
        raise ValueError("itemCount 应为 1–3 件道具")
    label = chinese(scene.get("sceneLabel"), "sceneLabel")
    if len(label) > 12:
        raise ValueError("中文场景标题应在 12 字以内")
    return {**entry, "meaning": sense, "sense": sense, "source": source,
            "sentence": sentence, "chunks": chunks, **lines,
            "scene": {**{key: scene[key] for key in CHOICES}, "itemCount": scene["itemCount"], "sceneLabel": label}}


def model_prompt(entry, supplied=None, correction=""):
    payload = {"教材条目": entry}
    if supplied is not None:
        validate_sentence(entry, supplied)
        payload["指定原句（仅作为待教句子）"] = supplied
    guide = (ROOT / "references/scene-director.md").read_text(encoding="utf-8")
    return "\n".join((guide, json.dumps(payload, ensure_ascii=False),
                      "输出 JSON schema", json.dumps(schema(entry), ensure_ascii=False),
                      ("上次草稿需修正 " + correction) if correction else ""))


def direct(entry, supplied=None):
    if supplied is not None:
        validate_sentence(entry, supplied)
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError(
            "没有找到 Codex CLI。可由当前 Agent 运行 --director-prompt，按其格式创作后用 --plan 继续。"
        )
    with tempfile.TemporaryDirectory(prefix="sentence-lesson-") as directory:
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
        if os.getenv("PAPER_SENTENCE_MODEL"):
            args[2:2] = ["-m", os.environ["PAPER_SENTENCE_MODEL"]]
        env = {k: v for k, v in os.environ.items() if not k.startswith("LISTENHUB_")}
        correction = ""
        for attempt in range(2):
            if result.exists():
                result.unlink()
            try:
                run = subprocess.run(
                    args,
                    input=model_prompt(entry, supplied, correction),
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
                return check(entry, json.loads(result.read_text()), supplied)
            except (ValueError, KeyError, TypeError) as exc:
                correction = str(exc)
        raise ValueError("编剧输出未通过校验：" + correction)
