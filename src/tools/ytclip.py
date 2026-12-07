#!/usr/bin/env python3
"""Download a YouTube video (or clip) as MP4 or GIF."""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.vid2gif import vid2gif as convert_to_gif


def download(url: str, output: str, quality: str = "720", start: str | None = None, end: str | None = None):
    """Download a YouTube video, optionally trimming to a time range."""
    if quality == "max":
        fmt = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"
    else:
        h = quality
        fmt = f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/best[height<={h}][ext=mp4]/best"

    cmd = [
        "yt-dlp",
        "-f", fmt,
        "--merge-output-format", "mp4",
        "-o", output,
    ]

    if start or end:
        # yt-dlp --download-sections syntax: *start-end
        s = start or "0"
        e = end or "inf"
        cmd += ["--download-sections", f"*{s}-{e}", "--force-keyframes-at-cuts"]

    cmd.append(url)

    print(f"Downloading{f' [{s}-{e}]' if start or end else ''}...")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("Error: yt-dlp failed", file=sys.stderr)
        sys.exit(1)


def resolve_filename(url: str, template: str) -> str:
    """Ask yt-dlp to expand an output template (e.g. %(title)s.gif) into a sanitized filename."""
    result = subprocess.run(
        ["yt-dlp", "--skip-download", "--print", "filename", "-o", template, url],
        capture_output=True, text=True,
    )
    lines = result.stdout.strip().splitlines()
    if result.returncode != 0 or not lines:
        print(result.stderr, file=sys.stderr)
        print("Error: could not resolve video title", file=sys.stderr)
        sys.exit(1)
    return lines[-1]


def main():
    parser = argparse.ArgumentParser(description="Download YouTube video as MP4 or GIF")
    parser.add_argument("url", help="YouTube URL")
    parser.add_argument("-o", "--output", help="Output file path (default: video title)")
    parser.add_argument("-s", "--start", help="Start time (e.g. 1:30, 0:05, 90)")
    parser.add_argument("-e", "--end", help="End time (e.g. 2:00, 0:15, 120)")
    parser.add_argument("--gif", action="store_true", help="Output as GIF instead of MP4")
    parser.add_argument("--fps", type=int, default=15, help="GIF frame rate (default: 15, only with --gif)")
    parser.add_argument("-w", "--width", type=int, default=-1, help="GIF width in pixels (only with --gif)")
    parser.add_argument("-q", "--quality", default="720",
                        help="Video height cap: 360, 480, 720, 1080, etc. or 'max' (default: 720)")
    args = parser.parse_args()

    ext = ".gif" if args.gif else ".mp4"
    if args.output:
        output = str(Path(args.output).with_suffix(ext))
    else:
        output = f"%(title)s{ext}"

    if args.gif:
        # The GIF is written by our own converter, not yt-dlp, so the title
        # template must be expanded up front.
        if not args.output:
            output = resolve_filename(args.url, output)
        # Download to a temp mp4 first, then convert
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_mp4 = str(Path(tmpdir) / "clip.mp4")
            download(args.url, tmp_mp4, args.quality, args.start, args.end)
            convert_to_gif(tmp_mp4, output, args.fps, args.width)
    else:
        download(args.url, output, args.quality, args.start, args.end)
        print(f"Saved to {output}")


if __name__ == "__main__":
    main()
