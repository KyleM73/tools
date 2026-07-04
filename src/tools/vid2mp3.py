#!/usr/bin/env python3
"""Download the audio track from web-embedded videos (Vimeo, YouTube, etc.) as MP3.

Give it one or more video/page URLs, or use --from-page to auto-discover links
on a listing page and grab each one. Login-gated videos work by handing yt-dlp
your logged-in browser session via --cookies-from-browser (or a cookies.txt file
via --cookies).

Examples:

    # A single video or page URL (the embedded player is auto-detected):
    vid2mp3 "https://example.com/watch/123" -o ~/audio

    # Discover and rip every video linked under a listing page, using the
    # browser profile that is currently logged in for gated content:
    vid2mp3 --from-page "https://example.com/videos/" --match '/videos/[a-z0-9-]+/$' --cookies-from-browser chrome -o ~/audio
"""

import argparse
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

# Invoke yt-dlp as a module so it works whether or not the console script is on PATH.
YT_DLP = [sys.executable, "-m", "yt_dlp"]

_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
       "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15")


def _fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def discover_links(listing_url: str, match: str | None) -> list[str]:
    """Scrape a listing page for links, keeping those whose URL matches `match`.

    If `match` is None, keep any link that lives strictly below the listing path
    (one or more path segments deeper on the same host).
    """
    html = _fetch_html(listing_url)
    base = urllib.parse.urlparse(listing_url)
    base_path = base.path if base.path.endswith("/") else base.path.rsplit("/", 1)[0] + "/"

    pat = re.compile(match) if match else None
    seen: set[str] = set()
    out: list[str] = []
    for href in re.findall(r'href=["\']([^"\']+)["\']', html):
        absu = urllib.parse.urljoin(listing_url, href.strip())
        absu, _, _ = absu.partition("#")  # drop fragment
        if absu in seen:
            continue
        parts = urllib.parse.urlparse(absu)
        if parts.netloc != base.netloc:
            continue
        if pat is not None:
            if not pat.search(absu):
                continue
        else:
            # default: strictly deeper than the listing path
            if not (parts.path.startswith(base_path) and parts.path.rstrip("/") != base_path.rstrip("/")):
                continue
        seen.add(absu)
        out.append(absu)
    return sorted(out)


def title_from_url(url: str) -> str:
    """.../videos/intro-to-widgets/ -> 'Intro To Widgets'."""
    path = urllib.parse.urlparse(url).path.rstrip("/")
    slug = path.rsplit("/", 1)[-1] or url
    return slug.replace("-", " ").replace("_", " ").strip().title()


def _fmt_duration(raw: str) -> str:
    try:
        secs = int(float(raw))
    except (TypeError, ValueError):
        return "  ?  "
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _common_opts(args) -> list[str]:
    opts: list[str] = []
    if args.cookies_from_browser:
        opts += ["--cookies-from-browser", args.cookies_from_browser]
    if args.cookies:
        opts += ["--cookies", args.cookies]
    if args.referer:
        opts += ["--referer", args.referer]
    if args.impersonate:
        opts += ["--impersonate", args.impersonate]
    if args.exclude_id:
        cond = " & ".join(f"id != {vid}" for vid in args.exclude_id)
        opts += ["--match-filter", cond]
    return opts


def probe(url: str, common: list[str]) -> tuple[list[dict], str]:
    """Return (entries, stderr) for the videos found at `url`, after filters.

    Each entry is {id, duration, title}. Does not download (--print implies simulate).
    """
    cmd = YT_DLP + common + [
        "--ignore-no-formats-error",
        "--no-warnings",
        "--print", "%(id)s\t%(duration)s\t%(title)s",
        url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    entries: list[dict] = []
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0]:
            entries.append({"id": parts[0], "duration": parts[1], "title": parts[2]})
    return entries, res.stderr


def download(url: str, common: list[str], outdir: Path, name: str | None,
             count: int, audio_format: str, quality: str,
             keep_video: bool, overwrite: bool) -> list[str]:
    """Download audio from `url`. Returns the list of final file paths written."""
    if name:
        tmpl = f"{name} - %(title)s.%(ext)s" if count > 1 else f"{name}.%(ext)s"
    else:
        tmpl = "%(title)s.%(ext)s"

    cmd = YT_DLP + common + [
        "-x",
        "--audio-format", audio_format,
        "--audio-quality", quality,
        "--embed-metadata",
        "--embed-thumbnail",
        "-o", str(outdir / tmpl),
        # Print the final path to stdout while still downloading.
        "--no-simulate", "--print", "after_move:filepath",
    ]
    if keep_video:
        cmd.append("-k")
    if not overwrite:
        cmd.append("--no-overwrites")
    cmd.append(url)

    # Stream yt-dlp's progress/warnings to the console (stderr); capture the
    # printed file paths from stdout.
    proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE)
    return [ln for ln in proc.stdout.splitlines() if ln.strip()]


def main():
    parser = argparse.ArgumentParser(
        description="Download audio (MP3) from web-embedded videos, with login support.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("urls", nargs="*", help="Video or page URL(s) to rip audio from")
    parser.add_argument("--from-page", metavar="URL",
                        help="Discover links on this listing page instead of passing URLs directly")
    parser.add_argument("--match", metavar="REGEX",
                        help="With --from-page: only keep discovered URLs matching this regex")
    parser.add_argument("-o", "--outdir", default=".",
                        help="Output directory (created if needed). Default: current dir")
    parser.add_argument("--referer", help="Referer header (required for domain-restricted Vimeo)")
    parser.add_argument("--cookies-from-browser", metavar="BROWSER[:PROFILE]",
                        help="Read login cookies from a browser, e.g. chrome, firefox, brave, edge, safari")
    parser.add_argument("--cookies", metavar="FILE", help="Path to a Netscape-format cookies.txt")
    parser.add_argument("--exclude-id", action="append", default=[], metavar="ID",
                        help="Skip a video by its host ID (repeatable) — e.g. a promo clip")
    parser.add_argument("--impersonate", metavar="TARGET",
                        help="Browser to impersonate (needs curl_cffi), e.g. chrome. Helps if a host blocks yt-dlp.")
    parser.add_argument("-f", "--format", default="mp3", dest="audio_format",
                        help="Audio format: mp3, m4a, opus, best (default: mp3)")
    parser.add_argument("-q", "--quality", default="0",
                        help="Audio quality: 0=best VBR .. 9, or a bitrate like 128K (default: 0)")
    parser.add_argument("--no-rename", action="store_true",
                        help="With --from-page, name files by the video's own title instead of the page slug")
    parser.add_argument("--keep-video", action="store_true", help="Keep the source video file too")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing files (default: skip)")
    parser.add_argument("-l", "--list", action="store_true", dest="list_only",
                        help="List what would be downloaded, then stop (no download)")
    args = parser.parse_args()

    if not args.urls and not args.from_page:
        parser.error("provide one or more URLs, or use --from-page")

    # Default the referer to the listing origin when discovering from a page.
    if args.from_page and not args.referer:
        p = urllib.parse.urlparse(args.from_page)
        args.referer = f"{p.scheme}://{p.netloc}/"

    # Resolve the list of target pages, remembering a per-page display name.
    targets: list[tuple[str, str | None]] = []  # (url, name_or_None)
    if args.from_page:
        try:
            links = discover_links(args.from_page, args.match)
        except Exception as exc:  # network / parse errors
            print(f"Error: could not read listing page: {exc}", file=sys.stderr)
            sys.exit(1)
        if not links:
            print(f"No links matched on {args.from_page}"
                  + (f" (regex: {args.match})" if args.match else ""), file=sys.stderr)
            sys.exit(1)
        for url in links:
            name = None if args.no_rename else title_from_url(url)
            targets.append((url, name))
        print(f"Discovered {len(links)} page(s)"
              + (f" matching {args.match!r}" if args.match else "") + ":\n")
        for url, name in targets:
            print(f"  {name or '(by video title)':<28}  {url}")
        print()
    else:
        for url in args.urls:
            targets.append((url, None))

    common = _common_opts(args)
    has_auth = bool(args.cookies_from_browser or args.cookies)

    # Probe each page so we can show a plan and pick clean filenames.
    if not has_auth:
        print("Note: no --cookies-from-browser / --cookies given; login-gated videos "
              "will show 0 results.\n", file=sys.stderr)
    print("Probing (this contacts the video host)...\n")
    plan: list[tuple[str, str | None, list[dict]]] = []
    for url, name in targets:
        entries, err = probe(url, common)
        label = name or url
        if entries:
            head = entries[0]
            extra = f"  (+{len(entries) - 1} more)" if len(entries) > 1 else ""
            print(f"  {label:<28}  {len(entries)} video  [{_fmt_duration(head['duration'])}]  "
                  f"{head['title']}{extra}")
        else:
            if not has_auth:
                hint = " — login required (pass --cookies-from-browser)"
            else:
                # Cookies were supplied but nothing was found: either the session
                # isn't actually logged in, or the player is injected by JavaScript
                # (yt-dlp only reads static HTML).
                hint = (" — logged in? if so the player is likely JS-injected; open the "
                        "page, copy its player.vimeo.com URL, and pass it directly")
            print(f"  {label:<28}  0 videos{hint}")
        plan.append((url, name, entries))

    total = sum(len(e) for _, _, e in plan)
    print(f"\n{total} video(s) to download.")
    if args.list_only:
        print("(--list: stopping before download.)")
        return
    if total == 0:
        print("Nothing to download.", file=sys.stderr)
        sys.exit(1)

    outdir = Path(args.outdir).expanduser()
    outdir.mkdir(parents=True, exist_ok=True)
    print(f"Saving audio to {outdir}\n")

    written: list[str] = []
    failed: list[str] = []
    for url, name, entries in plan:
        if not entries:
            continue
        print(f"── {name or url} ──")
        try:
            paths = download(url, common, outdir, name, len(entries),
                             args.audio_format, args.quality,
                             args.keep_video, args.overwrite)
            written.extend(paths)
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            print(f"  failed: {exc}", file=sys.stderr)
            failed.append(url)

    print(f"\nDone. {len(written)} file(s) written to {outdir}:")
    for p in written:
        print(f"  {Path(p).name}")
    if failed:
        print(f"\n{len(failed)} page(s) failed:", file=sys.stderr)
        for u in failed:
            print(f"  {u}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
