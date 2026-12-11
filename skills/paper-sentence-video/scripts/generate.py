#!/usr/bin/env python3
"""Generate a paper scene for learning one spoken sentence. All paths are relative to the installed skill or the caller."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from lesson import ROOT, lookup, model_prompt, direct, check
from verify import inspect


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, delete=False, encoding="utf-8"
    ) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
        name = f.name
    os.replace(name, path)


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def progress(message):
    print(message, flush=True, file=sys.stderr)


@contextmanager
def locked(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def voice_env():
    env = os.environ.copy()
    keys = {
        "LISTENHUB_API_KEY",
        "LISTENHUB_BASE_URL",
        "LISTENHUB_KEYCHAIN_SERVICE",
        "LISTENHUB_KEYCHAIN_ACCOUNT",
        "LISTENHUB_ZH_SPEAKER_ID",
        "LISTENHUB_EN_SPEAKER_ID",
    }
    if env.get("LISTENHUB_API_KEY") or env.get("LISTENHUB_KEYCHAIN_SERVICE"):
        return env
    if env.get("PAPER_SENTENCE_ENV_FILE"):
        files = [Path(env["PAPER_SENTENCE_ENV_FILE"]).expanduser()]
    else:
        files = [Path(".env")]
        root = Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        for name in ("paper-sentence-video", "paper-spelling-video"):
            config = root / name / "settings.json"
            if config.is_file():
                saved = read(config).get("voice_env_file")
                if saved:
                    files.append(Path(saved).expanduser())
    for file in files:
        if not file.is_file():
            continue
        values = {}
        for line in file.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.strip().removeprefix("export ").partition("=")
            if sep and k.strip() in keys:
                values[k.strip()] = v.strip().strip("'").strip('"')
        # Keep the credential and its API host together when choosing a fallback file.
        if values.get("LISTENHUB_API_KEY") or values.get("LISTENHUB_KEYCHAIN_SERVICE"):
            for key, value in values.items():
                env.setdefault(key, value)
            break
    return env


def preflight():
    missing = [
        m for m in ("PIL", "numpy", "playwright") if not importlib.util.find_spec(m)
    ]
    missing.extend(m for m in ("ffmpeg", "ffprobe") if not shutil.which(m))
    if missing:
        raise ValueError(
            "缺少运行依赖：" + ", ".join(missing) + "。请按 SKILL.md 中的环境说明安装。"
        )


def invoke(name, args, env=None):
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / name), *map(str, args)],
        check=True,
        env=env,
    )


def identity(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()[:16]


def build_id():
    h = hashlib.sha256()
    for part in ("scripts", "assets/stage"):
        for p in sorted((ROOT / part).rglob("*")):
            if (
                p.is_file()
                and "__pycache__" not in p.parts
                and p.suffix in (".py", ".js", ".html", ".json", ".mjs")
            ):
                h.update(p.relative_to(ROOT).as_posix().encode())
                h.update(p.read_bytes())
    return h.hexdigest()[:16]


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("word", help="教材中的一个完整词条（有空格时加引号）")
    arg.add_argument(
        "--out-dir",
        type=Path,
        default=Path(
            os.getenv(
                "PAPER_SENTENCE_OUTPUT_DIR", "outputs/儿童单词纸艺视频生成器/进阶版/样片"
            )
        ),
    )
    arg.add_argument(
        "--work-dir",
        type=Path,
        default=Path(os.getenv("PAPER_SENTENCE_WORK_DIR", "work/paper-sentence-video")),
    )
    actions = arg.add_mutually_exclusive_group()
    actions.add_argument("--lookup", action="store_true")
    actions.add_argument("--director-prompt", action="store_true")
    actions.add_argument("--plan-only", action="store_true")
    arg.add_argument(
        "--plan", type=Path, help="当前宿主 Agent 自动作课时可提供一份按规范产生的 JSON"
    )
    arg.add_argument(
        "--engine",
        choices=["auto", "listenhub", "say"],
        default=os.environ.get("PAPER_SENTENCE_TTS_ENGINE", "auto"),
    )
    arg.add_argument("--sentence", help="家长指定的完整英文原句，逐字保留")
    flags = arg.parse_args()
    if flags.sentence is not None and not flags.sentence.strip():
        arg.error("--sentence 需要一条完整的英文句子")
    entry = lookup(flags.word)
    if flags.lookup:
        print(json.dumps(entry, ensure_ascii=False))
        return
    if flags.director_prompt:
        print(model_prompt(entry, flags.sentence))
        return
    slug = re.sub(r"[^a-z0-9]+", "-", entry["word"].lower()).strip("-")[:70]
    unit = entry["unit"].replace(" ", "")
    stem = f"{unit}-{slug}-纸艺情境句"
    home = flags.work_dir.expanduser().resolve() / f"{unit}-{slug}"
    if flags.sentence is not None:
        home = home / ("provided-" + identity(flags.sentence))
    with locked(home / "job.lock"):
        plan_path = home / "lesson.json"
        example = ROOT / "assets" / "lessons" / (slug + ".json")
        if flags.plan:
            lesson = check(entry, read(flags.plan), flags.sentence)
        elif plan_path.is_file():
            lesson = check(entry, read(plan_path), flags.sentence)
        elif flags.sentence is None and example.is_file():
            lesson = check(entry, read(example))
        else:
            progress(
                f"教材已匹配 {entry['unit']} · {entry['word']}（{entry['meaning']}），正在创作单场景口语教案。"
            )
            lesson = direct(entry, flags.sentence)
        save(plan_path, lesson)
        if flags.plan_only:
            print(plan_path)
            return
        preflight()
        target = flags.out_dir.expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)
        render_id = build_id()
        conf = voice_env()
        conf.setdefault("PAPER_SENTENCE_AUDIO_CACHE", str(home / "voice-cache"))
        voices = {
            k: conf.get(k, "")
            for k in (
                "LISTENHUB_ZH_SPEAKER_ID",
                "LISTENHUB_EN_SPEAKER_ID",
                "LISTENHUB_BASE_URL",
                "PAPER_SENTENCE_SAY_ZH",
                "PAPER_SENTENCE_SAY_EN",
            )
        }
        job = home / identity(
            [
                lesson,
                flags.engine,
                voices,
                bool(
                    conf.get("LISTENHUB_API_KEY")
                    or conf.get("LISTENHUB_KEYCHAIN_SERVICE")
                ),
            ]
        )
        job.mkdir(exist_ok=True)
        render_plan = job / "lesson.json"
        save(render_plan, lesson)
        receipt = job / ("delivery-" + identity(str(target)) + ".json")
        if receipt.is_file():
            prior = read(receipt)
            old = Path(prior["video"])
            poster = Path(prior["poster"])
            if (
                prior.get("build") == render_id
                and old.is_file()
                and poster.is_file()
                and digest(old) == prior["sha256"]
                and digest(poster) == prior.get("poster_sha256")
            ):
                print(json.dumps(prior, ensure_ascii=False))
                return
        progress("生成角色示范、意群跟读和独立复述的配音。")
        invoke(
            "narrate.py",
            ["--lesson", render_plan, "--work", job, "--engine", flags.engine],
            env=conf,
        )
        timeline = read(job / "timing.json")
        duration = timeline["duration"]
        base = job / f"base-{render_id}-{identity(timeline)}.mp4"
        if not base.is_file():
            progress("渲染纸艺故事场景。")
            draft = job / "scene-render.mp4"
            invoke(
                "render_scene.py",
                [
                    "--lesson",
                    render_plan,
                    "--work",
                    job,
                    "--duration",
                    str(duration),
                    "--out",
                    draft,
                ],
            )
            os.replace(draft, base)
        progress("合成整句、跟读与口头复述画面，校验成片。")
        with tempfile.TemporaryDirectory(prefix=".paper-", dir=target) as temp:
            temp = Path(temp)
            mp4 = temp / "film.mp4"
            jpg = temp / "preview.jpg"
            invoke(
                "compose.py",
                [
                    "--lesson",
                    render_plan,
                    "--timing",
                    job / "timing.json",
                    "--base",
                    base,
                    "--audio",
                    job / "narration.wav",
                    "--out",
                    mp4,
                    "--poster",
                    jpg,
                ],
            )
            status = inspect(mp4, timeline)
            if not jpg.is_file() or jpg.stat().st_size < 1000:
                raise ValueError("成片缺少有效预览")
            sha = digest(mp4)
            poster_sha = digest(jpg)
            # Serialize final names even when two callers use different working directories.
            lock = (
                Path(tempfile.gettempdir())
                / f"paper-sentence-publish-{identity([str(target), stem])}.lock"
            )
            with locked(lock):
                name = stem
                v = 1
                while (target / (name + ".mp4")).exists() or (
                    target / (name + "-预览.jpg")
                ).exists():
                    v += 1
                    name = f"{stem}-v{v}"
                movie = target / (name + ".mp4")
                poster = target / (name + "-预览.jpg")
                os.replace(jpg, poster)
                try:
                    os.replace(mp4, movie)
                except BaseException:
                    poster.unlink(missing_ok=True)
                    raise
                result = {
                    "word": entry["word"],
                    "unit": entry["unit"],
                    "meaning": lesson["meaning"],
                    "sentence": lesson["sentence"],
                    "source": lesson["source"],
                    "video": str(movie),
                    "poster": str(poster),
                    "lesson": str(render_plan),
                    "timing": str(job / "timing.json"),
                    "sha256": sha,
                    "poster_sha256": poster_sha,
                    "build": render_id,
                    "checks": status,
                }
                save(receipt, result)
            print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
