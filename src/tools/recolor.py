#!/usr/bin/env python3
"""Image recoloring tools: B&W conversion and background removal."""

import argparse

import numpy as np
from PIL import Image


def mode_bw(input_path: str, output_path: str, threshold: int = 128):
    """Convert image to pure B&W and make white pixels transparent."""
    img = Image.open(input_path).convert("L")  # grayscale
    img = img.point(lambda x: 0 if x < threshold else 255, "1")  # pure B&W
    img = img.convert("RGBA")

    data = np.array(img)
    white = (data[:, :, :3] == 255).all(axis=2)
    data[white, 3] = 0  # white -> transparent

    Image.fromarray(data).save(output_path, "PNG")
    print(f"Saved to {output_path}")


def mode_bg(input_path: str, output_path: str, threshold: int = 240):
    """Remove near-white background, preserving the original colors of non-white content."""
    img = Image.open(input_path).convert("RGBA")
    data = np.array(img)

    # Pixels where R, G, and B are all above the threshold are considered background
    near_white = (data[:, :, :3] >= threshold).all(axis=2)
    data[near_white, 3] = 0  # background -> transparent

    Image.fromarray(data).save(output_path, "PNG")
    print(f"Saved to {output_path}")


def mode_grayscale_nobg(input_path: str, output_path: str, threshold: int = 240, rescale: bool = False):
    """Remove near-white background and convert remaining content to greyscale."""
    img = Image.open(input_path).convert("RGBA")
    data = np.array(img)

    # Remove near-white background
    near_white = (data[:, :, :3] >= threshold).all(axis=2)
    data[near_white, 3] = 0

    # Convert non-transparent pixels to greyscale
    opaque = data[:, :, 3] > 0
    gray = np.mean(data[:, :, :3], axis=2).astype(np.uint8)

    if rescale and opaque.any():
        lo = gray[opaque].min()
        hi = gray[opaque].max()
        if hi > lo:
            gray[opaque] = ((gray[opaque].astype(np.float64) - lo) / (hi - lo) * 255).astype(np.uint8)

    data[opaque, 0] = gray[opaque]
    data[opaque, 1] = gray[opaque]
    data[opaque, 2] = gray[opaque]

    Image.fromarray(data).save(output_path, "PNG")
    print(f"Saved to {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Image recoloring tools")
    parser.add_argument("input", help="Input image path")
    parser.add_argument("-o", "--output", help="Output PNG path (default: <input>_<mode>.png)")

    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--bw", action="store_true", help="Convert to B&W, white becomes transparent")
    mode.add_argument("--bg", action="store_true", help="Remove near-white background")
    mode.add_argument("--grayscale-nobg", action="store_true", help="Remove background and convert to greyscale")

    parser.add_argument(
        "-t", "--threshold", type=int, default=None,
        help="Brightness threshold 0-255. "
             "For --bw: pixels below become black, above become transparent (default: 128). "
             "For --bg/--grayscale-nobg: pixels with R,G,B all above this are removed (default: 240).",
    )
    parser.add_argument(
        "--rescale", action="store_true",
        help="With --grayscale-nobg: stretch contrast so the darkest pixel maps to black.",
    )
    args = parser.parse_args()

    stem = args.input.rsplit(".", 1)[0]

    if args.bw:
        output = args.output or f"{stem}_bw.png"
        mode_bw(args.input, output, args.threshold if args.threshold is not None else 128)
    elif args.bg:
        output = args.output or f"{stem}_nobg.png"
        mode_bg(args.input, output, args.threshold if args.threshold is not None else 240)
    elif args.grayscale_nobg:
        output = args.output or f"{stem}_bw.png"
        mode_grayscale_nobg(args.input, output, args.threshold if args.threshold is not None else 240, rescale=args.rescale)


if __name__ == "__main__":
    main()
