"""Render a silent, letter-free PaperCraft stage to MP4, or a review still."""

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

STAGE = Path(__file__).resolve().parents[1] / "assets" / "stage"
CAPTURE = STAGE / "vendor" / "papercraft" / "capture.py"
CHOICES = {
    "setting": ("park", "river", "classroom", "town", "home", "mountain"),
    "prop": ("bin", "river", "book", "sign", "box", "flag", "tree", "lamp"),
    "item": ("scrap", "water", "card", "leaf", "star", "letter", "ball"),
    "action": ("collect", "join", "unfold", "move", "sort", "point"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lesson", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--duration", required=True, type=float)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--still-at",
        type=float,
        help="Write one PNG at this second instead of the MP4.",
    )
    parser.add_argument(
        "--size", default="1080x1920", help="Output size, e.g. 540x960 for draft frames"
    )
    args = parser.parse_args()
    if not math.isfinite(args.duration) or args.duration <= 0:
        parser.error("--duration must be positive and finite")
    if args.still_at is not None and not 0 <= args.still_at <= args.duration:
        parser.error("--still-at must be inside the film")
    lesson = json.loads(args.lesson.read_text(encoding="utf-8"))
    scene = lesson.get("scene", {})
    if not isinstance(scene, dict):
        parser.error("lesson.scene must be an object")
    for key, values in CHOICES.items():
        if scene.get(key) not in values:
            parser.error(f"lesson.scene.{key} must be one of {', '.join(values)}")
    count = scene.get("itemCount", 3)
    if type(count) is not int or not 1 <= count <= 3:
        parser.error("lesson.scene.itemCount must be an integer from 1 to 3")
    if args.still_at is None and any(
        shutil.which(tool) is None for tool in ("ffmpeg", "ffprobe")
    ):
        parser.error("ffmpeg and ffprobe must be on PATH to export video")
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    suffix = ".png" if args.still_at is not None else ".mp4"
    if args.out.suffix.lower() != suffix:
        parser.error(f"--out must have extension {suffix}")
    # A per-run private web root keeps simultaneous lessons and failed renders independent.
    with tempfile.TemporaryDirectory(prefix="paper-stage-", dir=args.work) as temporary:
        project = Path(temporary).resolve()
        shutil.copytree(STAGE, project / "stage")
        config = {
            "scene": {key: scene[key] for key in CHOICES},
            "duration": args.duration,
        }
        config["scene"]["itemCount"] = count
        timing_path = args.work / "timing.json"
        if timing_path.is_file():
            timing = json.loads(timing_path.read_text(encoding="utf-8"))
            config["starts"] = timing.get("starts", {})
        (project / "stage" / "lesson.json").write_text(
            json.dumps(config), encoding="utf-8"
        )
        shot = (
            f"picture:time={args.still_at},30"
            if args.still_at is not None
            else f"picture:timeline={args.duration},30"
        )
        subprocess.run(
            [
                sys.executable,
                "-u",
                str(CAPTURE),
                str(project),
                shot,
                "--page",
                "stage/index.html",
                "--out",
                "frames",
                "--size",
                args.size,
            ],
            check=True,
        )
        source = project / "frames" / ("picture" + suffix)
        # Move into the destination atomically even when --work lives on another volume.
        with tempfile.NamedTemporaryFile(
            prefix=".stage-", suffix=suffix, dir=args.out.parent, delete=False
        ) as handle:
            staged = Path(handle.name)
        try:
            shutil.copyfile(source, staged)
            os.replace(staged, args.out)
        finally:
            staged.unlink(missing_ok=True)
    print(args.out.resolve())


if __name__ == "__main__":
    main()
