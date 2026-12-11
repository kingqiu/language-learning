#!/usr/bin/env python3
"""Build a bilingual lesson voice track and a sample-aligned visual timeline."""

import argparse
import array
import contextlib
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

RATE = 48000
FPS = 30
STAGES = ("intro", "discover", "story1", "story2", "memory", "prompt", "check")
DEFAULT_BASE = "https://api.marswave.ai/openapi"


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    temp.replace(path)


def put_json(path, data):
    atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@contextlib.contextmanager
def lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".narration.lock").open("a") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield


def lines_for(lesson):
    word = lesson["word"].strip()
    beats = lesson["beats"]
    parts = lesson.get("parts", [])
    left, right = lesson["focus"]
    if not word or not (0 <= left < right <= len(word)):
        raise ValueError("word 或 focus 区间无效")
    if (
        not isinstance(parts, list)
        or len(parts) not in (0, 2)
        or not all(isinstance(p, str) and p.strip() for p in parts)
    ):
        raise ValueError("parts 须为空列表或两个独立英文词的字符串列表")
    focus = [c for c in word[left:right] if c.isascii() and c.isalpha()]
    result = []
    for stage in STAGES:
        spoken = beats[stage]
        if not isinstance(spoken, str) or not spoken.strip():
            raise ValueError(f"beats.{stage} 需要一条中文旁白")
        result.append((stage, "zh", "narration", spoken.strip()))
        if stage in ("discover", "prompt", "check"):
            result.append((stage, "en", "word", word))
        if stage in ("story1", "story2") and parts:
            result.append(
                (stage, "en", "part", parts[0 if stage == "story1" else 1].strip())
            )
        if stage == "memory":
            # Letter names have their own source clips. A doubled letter is spoken twice.
            for letter in focus:
                result.append((stage, "en", "focus", letter.upper() + "."))
            result.append((stage, "en", "word", word))
    return result


def credential():
    if os.environ.get("LISTENHUB_API_KEY"):
        return os.environ["LISTENHUB_API_KEY"]
    service = os.environ.get("LISTENHUB_KEYCHAIN_SERVICE")
    if not service:
        return None
    if not shutil.which("security"):
        raise RuntimeError("指定的 Keychain 凭据需要 macOS security")
    cmd = ["security", "find-generic-password", "-s", service, "-w"]
    if os.environ.get("LISTENHUB_KEYCHAIN_ACCOUNT"):
        cmd += ["-a", os.environ["LISTENHUB_KEYCHAIN_ACCOUNT"]]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if proc.returncode or not proc.stdout.strip():
        raise RuntimeError("无法读取指定的 Keychain 条目；可使用 --engine say")
    return proc.stdout.strip()


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        redirect = super().redirect_request(req, fp, code, msg, headers, newurl)
        if (
            redirect
            and urllib.parse.urlsplit(req.full_url).netloc
            != urllib.parse.urlsplit(newurl).netloc
        ):
            redirect.remove_header("Authorization")
        return redirect


class AudioHttpError(RuntimeError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"音频服务 HTTP {status}")


def request(url, key=None, body=None):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise RuntimeError("音频服务和下载地址必须使用 HTTPS")
    headers = {"User-Agent": "paper-spelling-video/1"}
    if key:
        headers["Authorization"] = "Bearer " + key
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        url, json.dumps(body).encode() if body is not None else None, headers
    )
    try:
        with urllib.request.build_opener(SafeRedirect()).open(
            req, timeout=50
        ) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        # HTTPError.__str__ can include a signed URL. Never print the raw exception.
        raise AudioHttpError(exc.code) from None
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"音频服务连接失败 ({type(exc).__name__})") from None


def api(url, key, body=None):
    result = json.loads(request(url, key, body))
    if result.get("code", 0) != 0:
        raise RuntimeError("音频服务拒绝此操作，代码 " + str(result["code"]))
    data = result.get("data", result)
    if not isinstance(data, dict):
        raise RuntimeError("音频服务未返回所需对象")
    return data


def online_sources(folder, unique, voices, key, base, resume_id, title):
    """One paid batch; only read-only fetches may be repeated after submission."""
    receipt = folder / "job.json"
    audio, timing = folder / "batch.audio", folder / "batch.srt"
    if audio.is_file() and timing.is_file():
        return audio, timing
    state = read_json(receipt) if receipt.exists() else {}
    if resume_id:
        if state.get("episode_id") not in (None, resume_id):
            raise ValueError("该缓存已有另一个任务 ID")
        state = {"episode_id": resume_id}
        put_json(receipt, state)
    if not state:
        # A network failure *after* submission can hide a successful charge.
        put_json(receipt, {"state": "submitting"})
        try:
            result = api(
                base + "/v1/flow-speech/episodes/tts",
                key,
                {
                    "title": title,
                    "scripts": [
                        {"content": txt, "speakerId": voices[lang]}
                        for lang, txt in unique
                    ],
                },
            )
        except AudioHttpError as exc:
            # Definitive validation/auth/route rejection allows a corrected invocation.
            if exc.status in (400, 401, 403, 404, 405, 422):
                receipt.unlink(missing_ok=True)
            raise
        if not result.get("episodeId"):
            raise RuntimeError("服务未提供 episodeId。核对原任务后以 --resume-id 恢复")
        state = {"episode_id": result["episodeId"]}
        put_json(receipt, state)
    if not state.get("episode_id"):
        raise RuntimeError(
            "上一笔提交结果未知。请核对服务记录并用 --resume-id 恢复原任务"
        )
    endpoint = (
        base
        + "/v1/flow-speech/episodes/"
        + urllib.parse.quote(state["episode_id"], safe="")
    )
    deadline = time.monotonic() + 240
    last_error = ""
    while time.monotonic() < deadline:
        try:
            result = api(endpoint, key)
        except RuntimeError as exc:
            last_error = str(exc)
            if any(f"HTTP {i}" in last_error for i in (400, 401, 403, 404)):
                break
            time.sleep(3)
            continue
        last_error = ""
        if result.get("processStatus") == "failed":
            raise RuntimeError("原配音任务失败，未重新提交；任务 ID 见缓存 job.json")
        if result.get("processStatus") == "success":
            for field, path in [("audioUrl", audio), ("subtitlesUrl", timing)]:
                if path.is_file():
                    continue
                if not result.get(field):
                    raise RuntimeError(f"原任务缺少 {field}；重跑只检查原任务")
                data = request(result[field])
                if not data:
                    raise RuntimeError(f"原任务的 {field} 下载为空")
                atomic(path, data)
            return audio, timing
        time.sleep(3)
    raise RuntimeError(f"原配音尚未可用 {last_error}；重跑会继续查询已保存的任务 ID")


def pcm(data=None, path=None, filters=None):
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path) if path else "pipe:0"]
    if filters:
        cmd += ["-af", filters]
    cmd += ["-ar", str(RATE), "-ac", "1", "-f", "s16le", "-"]
    out = subprocess.run(
        cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    if out.returncode:
        raise RuntimeError("FFmpeg 无法解码或调整配音，请核对缓存音频")
    return out.stdout


def trim(data):
    samples = array.array("h")
    samples.frombytes(data)
    if sys.byteorder != "little":
        samples.byteswap()
    block = RATE // 100
    rms = [
        math.sqrt(
            sum(v * v for v in samples[k : k + block]) / len(samples[k : k + block])
        )
        for k in range(0, len(samples), block)
    ]
    active = [i for i, v in enumerate(rms) if v > 70]
    if not active:
        raise ValueError("发现静音配音片段")
    lo = max(0, active[0] - 3) * block
    hi = min(len(samples), (active[-1] + 6) * block)
    active_energy = [v * v for v in rms if v > 420]
    if not active_energy:
        raise ValueError("配音片段能量过低")
    gain = min(
        3500 / math.sqrt(statistics.mean(active_energy)),
        29000 / max(abs(v) for v in samples[lo:hi]),
    )
    normalized = array.array("h", (round(v * gain) for v in samples[lo:hi]))
    if sys.byteorder != "little":
        normalized.byteswap()
    return normalized.tobytes()


def unique_sources(lines):
    return list(dict.fromkeys((lang, txt) for _, lang, _, txt in lines))


def parse_srt(text):
    def seconds(t):
        h, m, s = t.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)

    entries = []
    for block in re.split(
        r"\n\s*\n", text.strip().lstrip("\ufeff").replace("\r\n", "\n")
    ):
        lines = block.splitlines()
        row = next((i for i, v in enumerate(lines) if "-->" in v), None)
        if row is None:
            continue
        a, b = lines[row].split("-->")
        entries.append(
            (
                seconds(a.strip()),
                seconds(b.strip().split()[0]),
                "".join(lines[row + 1 :]),
            )
        )
    return entries


def split_batch(audio, srt, unique):
    chunks = parse_srt(srt.read_text(encoding="utf-8-sig"))
    source = pcm(path=audio)

    def norm(txt):
        return "".join(c.casefold() for c in txt if c.isalnum())

    pos, ranges = 0, []
    for _, wanted in unique:
        start = pos
        combined = ""
        expected = norm(wanted)
        while pos < len(chunks) and (pos == start or len(combined) < len(expected)):
            combined += norm(chunks[pos][2])
            pos += 1
        if combined != expected:
            raise ValueError("音频字幕与原始旁白不对应，已保留原任务，未按估计切分")
        ranges.append(chunks[start][0])
    if pos != len(chunks) or any(b <= a for a, b in zip(ranges, ranges[1:])):
        raise ValueError("配音字幕的时间顺序不完整")
    ranges.append(len(source) / (RATE * 2))
    return {
        item: trim(source[round(a * RATE) * 2 : round(b * RATE) * 2])
        for item, a, b in zip(unique, ranges, ranges[1:])
    }


def local_clips(folder, unique, voices):
    clips = {}
    for idx, (lang, text) in enumerate(unique):
        path = folder / f"{idx}.aiff"
        if not path.is_file():
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                temp_audio = Path(temp) / "utterance.aiff"
                proc = subprocess.run(
                    [
                        "say",
                        "-v",
                        voices[lang],
                        "-r",
                        "208" if lang == "zh" else "155",
                        "-o",
                        str(temp_audio),
                        "--",
                        text,
                    ],
                    capture_output=True,
                )
                if proc.returncode or not temp_audio.exists():
                    raise RuntimeError(
                        'macOS say 合成失败，请用 say -v "?" 核对可用音色'
                    )
                temp_audio.replace(path)
        clips[(lang, text)] = trim(pcm(path=path))
    return clips


def schedule(lines, clips):
    frame_samples = RATE // FPS
    shot_lines = {s: [] for s in STAGES}
    for stage, lang, role, text in lines:
        shot_lines[stage].append((lang, role, text, clips[(lang, text)]))

    def measure(stage):
        # Frame padding ensures distinct words do not touch; the prompt ends at the writing pause.
        return (
            4
            + sum(
                math.ceil((len(data) // 2) / frame_samples)
                for _, _, _, data in shot_lines[stage]
            )
            + 6 * (len(shot_lines[stage]) - 1)
        )

    lengths = {s: measure(s) for s in STAGES}
    pre = sum(lengths[s] for s in STAGES[:-1])
    # Leave breathing room in the story, while keeping the look-away cue next to the dictated word.
    extra = max(0, 33 * FPS - pre)
    for i in range(extra):
        stage = ("story1", "story2", "discover", "intro", "memory")[i % 5]
        lengths[stage] += 1
    pre += extra
    check = pre + 10 * FPS
    end = max(50 * FPS, check + lengths["check"] + 2 * FPS)
    if end > 60 * FPS:
        return None, end / FPS
    cursor = 0
    starts, segs = {}, []
    track = bytearray(end * frame_samples * 2)
    for stage in STAGES:
        if stage == "check":
            cursor = check
        starts[stage] = round(cursor / FPS, 6)
        sequence = shot_lines[stage]
        pos = (cursor + 4) * frame_samples
        for idx, (lang, role, text, data) in enumerate(sequence):
            if stage == "prompt" and idx == len(sequence) - 1:
                pos = pre * frame_samples - len(data) // 2
            stop = pos + len(data) // 2
            track[pos * 2 : stop * 2] = data
            segs.append(
                dict(
                    stage=stage,
                    lang="zh-CN" if lang == "zh" else "en-US",
                    role=role,
                    text=text,
                    start=round(pos / RATE, 6),
                    end=round(stop / RATE, 6),
                )
            )
            pos = (math.ceil(stop / frame_samples) + 6) * frame_samples
        cursor += lengths[stage]
    return (
        track,
        dict(
            duration=round(end / FPS, 6),
            fps=FPS,
            sample_rate_hz=RATE,
            starts=starts,
            silence=dict(start=round(pre / FPS, 6), end=round(check / FPS, 6)),
            segments=segs,
        ),
    ), end / FPS


def compress(clips):
    import io

    adjusted = {}
    for key, data in clips.items():
        # Keep the model word/letter at its natural rate, and only modestly tighten narration.
        if key[0] != "zh" or len(data) < RATE * 2:
            adjusted[key] = data
            continue
        temp = io.BytesIO()
        with wave.open(temp, "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            wav.writeframes(data)
        adjusted[key] = trim(pcm(data=temp.getvalue(), filters="atempo=1.14"))
    return adjusted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lesson", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument(
        "--engine",
        choices=("say", "listenhub", "auto"),
        default=os.environ.get("PAPER_SPELLING_TTS_ENGINE", "auto"),
    )
    parser.add_argument(
        "--resume-id",
        help="Recover a known ListenHub episode after an interrupted submission",
    )
    args = parser.parse_args()
    lesson = read_json(args.lesson)
    lines = lines_for(lesson)
    if sum(len(t) for _, lang, _, t in lines if lang == "zh") > 230:
        raise ValueError("七段中文旁白过长，请缩短后重试")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("需要 FFmpeg；请安装后重跑")
    key = credential() if args.engine != "say" else None
    engine = ("listenhub" if key else "say") if args.engine == "auto" else args.engine
    if engine == "listenhub" and not key:
        raise ValueError("ListenHub 需要 LISTENHUB_API_KEY 或已配置的 Keychain 条目")
    if args.resume_id and engine != "listenhub":
        raise ValueError("--resume-id 需要 ListenHub 凭据")
    if engine == "say" and not shutil.which("say"):
        raise RuntimeError("未找到 macOS say，可设置 ListenHub 凭据")
    base = os.environ.get("LISTENHUB_BASE_URL", DEFAULT_BASE).rstrip("/")
    url = urllib.parse.urlsplit(base)
    if engine == "listenhub" and (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
    ):
        raise ValueError("LISTENHUB_BASE_URL 需要不含凭据和查询参数的 HTTPS API 根路径")
    if engine == "say":
        voices = {
            "zh": os.environ.get("PAPER_SPELLING_SAY_ZH", "Tingting"),
            "en": os.environ.get("PAPER_SPELLING_SAY_EN", "Samantha"),
        }
    else:
        voices = {
            "zh": os.environ.get("LISTENHUB_ZH_SPEAKER_ID", "CN-Man-Beijing-V2"),
            "en": os.environ.get("LISTENHUB_EN_SPEAKER_ID", "cozy-man-english"),
        }
    unique = unique_sources(lines)
    identity = json.dumps(
        [1, engine, base if engine == "listenhub" else "", voices, unique],
        ensure_ascii=False,
    ).encode()
    batch_key = hashlib.sha256(identity).hexdigest()
    cache = (
        Path(os.environ.get("PAPER_SPELLING_AUDIO_CACHE") or args.work / ".voice-cache")
        / batch_key
    )
    work = args.work
    with lock(work), lock(cache):
        if engine == "say":
            clips = local_clips(cache, unique, voices)
        else:
            audio, srt = online_sources(
                cache,
                unique,
                voices,
                key,
                base,
                args.resume_id,
                lesson["word"] + " spelling",
            )
            clips = split_batch(audio, srt, unique)
        result, duration = schedule(lines, clips)
        speed = 1.0
        if result is None:
            speed = 1.14
            result, duration = schedule(lines, compress(clips))
        if result is None:
            raise ValueError(
                f"保留自然英文读音及十秒默写后仍需 {duration:.1f} 秒。请缩短中文台词，原配音缓存已保留"
            )
        track, info = result
        # Preserve the saved provider job and raw takes even when composing or rendering fails.
        info.update(
            engine=engine,
            narration_speed=speed,
            voices=voices
            if engine == "say"
            else {
                "zh": "原野"
                if voices["zh"] == "CN-Man-Beijing-V2"
                else "configured zh-CN voice",
                "en": "Mars"
                if voices["en"] == "cozy-man-english"
                else "configured en-US voice",
            },
        )
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            target = Path(tmp) / "narration.wav"
            with wave.open(str(target), "wb") as wav:
                wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
                wav.writeframes(track)
            target.replace(work / "narration.wav")
        put_json(work / "timing.json", info)
    print(
        f"{engine}: {info['duration']:.2f}s; dictation {info['silence']['start']:.2f}–{info['silence']['end']:.2f}s"
    )


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
    ) as exc:
        sys.exit(str(exc))
