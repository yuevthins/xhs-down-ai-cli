#!/usr/bin/env python3
"""
Send supported URLs to Downie 4 and keep the output under the XHS download root.

Downie must be able to handle the URL itself. This helper is a handoff layer, not
an XHS parser or cookie extractor.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode

from xhs_paths import get_output_dir


URL_RE = re.compile(r"https?://[^\s\"'<>，。；、]+")


def extract_urls(values):
    urls = []
    for value in values:
        matches = URL_RE.findall(value)
        if matches:
            urls.extend(matches)
        elif value.startswith(("http://", "https://")):
            urls.append(value)
    return urls


def build_downie_url(url, destination, postprocessing="", uge=False):
    params = {
        "url": url,
        "destination": str(destination),
    }
    if postprocessing:
        params["postprocessing"] = postprocessing
    if uge:
        params["action"] = "open_in_uge"
    return "downie://XUOpenURL?" + urlencode(params)


def main():
    parser = argparse.ArgumentParser(
        description="Queue URLs in Downie 4 with the XHS download folder as destination."
    )
    parser.add_argument("urls", nargs="*", help="URLs or share text containing URLs")
    parser.add_argument("-f", "--file", help="Plain text file containing URLs")
    parser.add_argument(
        "-o",
        "--output",
        help="Destination folder. Defaults to the XHS download root.",
    )
    parser.add_argument(
        "--postprocessing",
        choices=["mp4", "audio", "permute"],
        default="",
        help="Downie postprocessing option.",
    )
    parser.add_argument(
        "--uge",
        action="store_true",
        help="Open URL in Downie User-Guided Extraction.",
    )
    parser.add_argument(
        "--bundle-id",
        default="com.charliemonroe.Downie-4",
        help="Downie bundle identifier.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print Downie URLs without opening the app.",
    )
    args = parser.parse_args()

    values = list(args.urls)
    if args.file:
        values.append(Path(args.file).expanduser().read_text(encoding="utf-8"))

    urls = extract_urls(values)
    if not urls:
        print("No URLs found.", file=sys.stderr)
        return 2

    destination = Path(args.output).expanduser() if args.output else get_output_dir()
    destination.mkdir(parents=True, exist_ok=True)

    queued = 0
    for url in urls:
        downie_url = build_downie_url(
            url,
            destination,
            postprocessing=args.postprocessing,
            uge=args.uge,
        )
        if args.dry_run:
            print(downie_url)
        else:
            subprocess.run(["open", "-b", args.bundle_id, downie_url], check=True)
            queued += 1

    if not args.dry_run:
        print(f"queued={queued}")
        print(f"destination={destination}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
