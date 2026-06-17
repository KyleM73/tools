#!/usr/bin/env python3
"""Convert a video (MP4, MOV, etc.) to a GIF using ffmpeg with palette optimization."""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path


def vid2gif(input_path: str, output_path: str, fps: int = 15, width: int = -1,
            start: str | None = None, end: str | None = None, height: int = -1):
    """Convert video to GIF using a two-pass ffmpeg palette approach for quality."""
    inp = Path(input_path)
    if not inp.exists():
        print(f"Error: {input_path} not found", file=sys.stderr)
        sys.exit(1)

    if width > 0 and height > 0:
        scale = f"scale={width}:{height}:flags=lanczos"
    elif width > 0:
        scale = f"scale={width}:-1:flags=lanczos"
    elif height > 0:
        scale = f"scale=-1:{height}:flags=lanczos"
    else:
        scale = "scale=trunc(iw/2)*2:trunc(ih/2)*2:flags=lanczos"

    time_args: list[str] = []
    if start:
        time_args += ["-ss", start]
    if end:
        time_args += ["-to", end]

    with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
        palette = tmp.name

        # Pass 1: generate optimal palette
        result = subprocess.run(
            [
                "ffmpeg", "-y", *time_args, "-i", str(inp),
                "-vf", f"fps={fps},{scale},palettegen=stats_mode=diff",
                palette,
            ],
            capture_output=True,
        )
        if result.returncode != 0:
            print(result.stderr.decode(), file=sys.stderr)
            sys.exit(1)

        # Pass 2: encode GIF using the palette
        result = subprocess.run(
            [
                "ffmpeg", "-y", *time_args, "-i", str(inp), "-i", palette,
                "-lavfi", f"fps={fps},{scale} [x]; [x][1:v] paletteuse=dither=floyd_steinberg",
                "-f", "gif",
                output_path,
            ],
            capture_output=True,
        )
        if result.returncode != 0:
            print(result.stderr.decode(), file=sys.stderr)
            sys.exit(1)

    print(f"Saved to {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Convert video to GIF")
    parser.add_argument("input", help="Input video path")
    parser.add_argument("-o", "--output", help="Output GIF path (default: <input>.gif)")
    parser.add_argument("--fps", type=int, default=15, help="Frame rate (default: 15)")
    parser.add_argument("-w", "--width", type=int, default=-1, help="Output width in pixels (preserves aspect ratio). Default: original size.")
    parser.add_argument("-q", "--height", type=int, default=-1, help="Output height in pixels (preserves aspect ratio). Default: original size.")
    parser.add_argument("-s", "--start", help="Start time (e.g. 0:25 or 00:00:25)")
    parser.add_argument("-e", "--end", help="End time (e.g. 0:29 or 00:00:29)")
    args = parser.parse_args()

    output = args.output or str(Path(args.input).with_suffix(".gif"))
    vid2gif(args.input, output, args.fps, args.width, args.start, args.end, args.height)


if __name__ == "__main__":
    main()
