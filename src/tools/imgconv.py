#!/usr/bin/env python3
"""Convert images between formats (HEIC, PDF, JPG, PNG, etc.)."""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

HEIC_EXTENSIONS = {".heic", ".heif"}


def _open_heic(path: Path) -> Image.Image:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    return Image.open(path)


def _convert_pdf(path: Path, dpi: int = 200) -> list[Image.Image]:
    """Convert a PDF file to a list of PIL images (one per page) via pdftoppm."""
    if not shutil.which("pdftoppm"):
        print("Error: pdftoppm not found (install poppler or xpdf)", file=sys.stderr)
        sys.exit(1)

    with tempfile.TemporaryDirectory() as tmpdir:
        root = str(Path(tmpdir) / "page")
        subprocess.run(
            ["pdftoppm", "-r", str(dpi), str(path), root],
            check=True, capture_output=True, text=True,
        )
        pages = sorted(Path(tmpdir).glob("page-*.ppm"))
        if not pages:
            print("Error: pdftoppm produced no output", file=sys.stderr)
            sys.exit(1)
        return [Image.open(p).copy() for p in pages]


def _save(img: Image.Image, output_path: str, fmt: str, quality: int):
    if fmt == "jpg":
        img = img.convert("RGB")
        img.save(output_path, "JPEG", quality=quality)
    else:
        img.save(output_path, "PNG")


def convert(input_path: str, output_path: str | None, fmt: str = "png", quality: int = 95):
    inp = Path(input_path)
    if not inp.exists():
        print(f"Error: {input_path} not found", file=sys.stderr)
        sys.exit(1)

    suffix = ".jpg" if fmt == "jpg" else ".png"
    ext = inp.suffix.lower()

    if ext in HEIC_EXTENSIONS:
        img = _open_heic(inp)
        out = output_path or str(inp.with_suffix(suffix))
        _save(img, out, fmt, quality)
        print(f"Saved to {out}")

    elif ext == ".pdf":
        images = _convert_pdf(inp)
        if len(images) == 1:
            out = output_path or str(inp.with_suffix(suffix))
            _save(images[0], out, fmt, quality)
            print(f"Saved to {out}")
        else:
            parent = Path(output_path).parent if output_path else inp.parent
            for i, img in enumerate(images):
                out = str(parent / f"{inp.stem}_{i + 1}{suffix}")
                _save(img, out, fmt, quality)
                print(f"Saved to {out}")

    else:
        # Generic Pillow conversion for any other format Pillow can open
        img = Image.open(inp)
        out = output_path or str(inp.with_suffix(suffix))
        _save(img, out, fmt, quality)
        print(f"Saved to {out}")


def main():
    parser = argparse.ArgumentParser(description="Convert images between formats")
    parser.add_argument("inputs", nargs="+", help="Input file(s)")
    parser.add_argument(
        "-f", "--format", choices=["png", "jpg"], default="png",
        help="Output format (default: png)",
    )
    parser.add_argument(
        "-o", "--output",
        help="Output path (only valid with a single input)",
    )
    parser.add_argument(
        "-q", "--quality", type=int, default=95,
        help="JPEG quality 1-95 (default: 95, only used with --format jpg)",
    )
    args = parser.parse_args()

    if args.output and len(args.inputs) > 1:
        print("Error: -o/--output can only be used with a single input file", file=sys.stderr)
        sys.exit(1)

    for input_path in args.inputs:
        convert(input_path, args.output, args.format, args.quality)


if __name__ == "__main__":
    main()
