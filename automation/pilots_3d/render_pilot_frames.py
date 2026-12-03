"""Resumable, bounded server render for a review-only pilot scene."""

import argparse
import sys
import time
from pathlib import Path

import bpy


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=int, choices=(8, 12, 16, 32), default=12)
    parser.add_argument("--step", type=int, choices=(1, 2), default=1)
    args = parser.parse_args(argv)
    scene = bpy.context.scene
    if args.start < scene.frame_start or args.end > scene.frame_end or args.end - args.start > 119:
        parser.error("render one in-bounds chunk of at most 120 frames")
    args.out.mkdir(parents=True, exist_ok=True)
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.taa_render_samples = args.samples
    start = time.monotonic()
    for number in range(args.start, args.end + 1, args.step):
        output_number = (number + 1) // args.step if args.step == 2 else number
        path = args.out / f"frame_{output_number:04d}.png"
        if path.is_file() and path.stat().st_size > 50000:
            continue
        scene.frame_set(number)
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        print(f"FRAME_OK {number} elapsed={time.monotonic() - start:.1f}", flush=True)


if __name__ == "__main__":
    main()
