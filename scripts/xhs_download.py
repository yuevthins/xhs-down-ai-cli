#!/usr/bin/env python3
"""
XHS Note Downloader — 小红书笔记下载器
Download title, text (markdown), images (no watermark), and video (best quality).

Usage:
    python3 xhs_download.py "https://www.xiaohongshu.com/explore/xxx"
    python3 xhs_download.py URL1 URL2 -o ./output -c "a1=xxx; webId=yyy"
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from xhs_paths import DEFAULT_OUTPUT_DIR

try:
    import requests
except ImportError:
    print("需要 requests 库: pip install requests")
    sys.exit(1)

# ─── Constants ────────────────────────────────────────────────────────────────

XHS_NOTE_URL_PATTERN = re.compile(
    r"xiaohongshu\.com/(?:explore/|discovery/item/|user/profile/[^/?#]+/)([a-f0-9]{24})"
)

XHS_SHORT_LINK_PATTERN = re.compile(r"https?://xhslink\.com/\S+")

SNS_IMG_CDN_DOMAINS = [
    "sns-img-bd.xhscdn.com",
    "sns-img-hw.xhscdn.com",
    "sns-img-qc.xhscdn.com",
    "sns-img-ws.xhscdn.com",
    "sns-img-al.xhscdn.com",
    "sns-img-ak.xhscdn.com",
]

FALLBACK_CDN = "ci.xiaohongshu.com"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.xiaohongshu.com/",
}

WINDOWS_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$", re.I)
CHINESE_PUNCT = re.compile("[，。；：！？、\u2018\u2019\u201c\u201d【】《》…—～·（）\\[\\]{}()]")


# ─── URL & ID Extraction ─────────────────────────────────────────────────────


def extract_note_id(url: str) -> str | None:
    """Extract 24-char hex note ID from XHS URL."""
    m = XHS_NOTE_URL_PATTERN.search(url)
    return m.group(1) if m else None


def resolve_short_url(url: str) -> str:
    """Resolve xhslink.com short URLs to full xiaohongshu.com URLs.

    Short links redirect via HTTP 302 to the full URL containing
    the note ID and xsec_token (which allows cookie-free access).
    """
    try:
        resp = requests.head(
            url,
            headers={"User-Agent": DEFAULT_HEADERS["User-Agent"]},
            allow_redirects=True,
            timeout=10,
        )
        if "xiaohongshu.com" in resp.url:
            return resp.url
    except Exception:
        pass
    # Fallback: GET with full headers
    try:
        resp = requests.get(
            url,
            headers=DEFAULT_HEADERS,
            allow_redirects=True,
            timeout=15,
        )
        return resp.url
    except Exception:
        return url


def normalize_url(raw: str) -> str:
    """Normalize any XHS URL input to a usable fetch URL.

    Handles:
    - Direct explore/discovery URLs (pass through)
    - xhslink.com short links (resolve via redirect)
    - Share text blobs like "标题... http://xhslink.com/o/xxx 复制后打开..."
    """
    raw = raw.strip()

    # Already a full xiaohongshu.com URL
    if extract_note_id(raw):
        return raw

    # Extract short link from share text
    short_match = XHS_SHORT_LINK_PATTERN.search(raw)
    if short_match:
        short_url = short_match.group(0)
        print(f"  Resolving short link: {short_url[:50]}...")
        resolved = resolve_short_url(short_url)
        if extract_note_id(resolved):
            return resolved
        print("  [WARN] Short link did not resolve to a note URL")

    return raw


# ─── HTML Parsing ─────────────────────────────────────────────────────────────


def parse_initial_state(html: str, note_id: str) -> dict | None:
    """Extract __INITIAL_STATE__ from HTML and find the note object."""
    match = re.search(r"__INITIAL_STATE__\s*=\s*(\{.+\})", html, re.DOTALL)
    if not match:
        return None

    raw = match.group(1)
    # XHS sometimes uses JS `undefined` — replace with JSON-safe null
    raw = re.sub(r"\bundefined\b", "null", raw)

    try:
        state = json.loads(raw)
    except json.JSONDecodeError:
        return None

    note_map = state.get("note", {}).get("noteDetailMap", {})
    detail = note_map.get(note_id)
    if not detail:
        # Fallback: first available note in the map
        detail = next(iter(note_map.values()), None) if note_map else None
    if not detail:
        return None

    return detail.get("note")


# ─── Note Data Extraction ────────────────────────────────────────────────────


def extract_note_data(note: dict) -> dict:
    """Parse raw note object into structured data."""
    # Tags
    tags = [t["name"] for t in note.get("tagList", []) if t.get("name")]

    # Date: timestamp → YYYYMMDD
    ts = note.get("time")
    if isinstance(ts, (int, float)):
        from datetime import datetime, timezone

        publish_date = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime(
            "%Y%m%d"
        )
    elif isinstance(ts, str):
        publish_date = ts[:8]
    else:
        publish_date = ""

    # Author
    user = note.get("user", {})
    author = {
        "userId": user.get("userId", ""),
        "nickname": user.get("nickname", ""),
        "avatar": user.get("avatar", ""),
    }

    # Images — no watermark + LivePhoto detection
    images = []
    for img in note.get("imageList", []):
        url_default = img.get("urlDefault", "") or img.get("url", "")
        if url_default:
            # LivePhoto: video layer stored in stream.h264[0].masterUrl
            live_url = ""
            stream = img.get("stream") or {}
            h264 = stream.get("h264") or []
            if h264 and isinstance(h264, list):
                live_url = h264[0].get("masterUrl", "")
            # Fallback: livePhoto field
            if not live_url:
                live_photo = img.get("livePhoto") or {}
                live_url = live_photo.get("url", "")
            images.append(
                {
                    "url": pick_best_image_url(url_default),
                    "original": url_default,
                    "width": img.get("width"),
                    "height": img.get("height"),
                    "livePhotoUrl": live_url,
                }
            )

    # Video — best quality
    video = None
    v = note.get("video")
    if v:
        stream = v.get("media", {}).get("stream", {})
        best_url = select_best_video(stream) or v.get("url", "")
        if best_url:
            video = {
                "url": best_url,
                "cover": (v.get("cover") or {}).get("urlDefault", ""),
                "duration": v.get("duration"),
            }

    # Stats
    info = note.get("interactInfo", {})

    def _count(val):
        if isinstance(val, (int, float)):
            return int(val)
        if isinstance(val, str):
            return int(val) if val.isdigit() else 0
        return 0

    stats = {
        "likes": _count(info.get("likedCount")),
        "collects": _count(info.get("collectedCount")),
        "comments": _count(info.get("commentCount")),
        "shares": _count(info.get("shareCount")),
    }

    return {
        "noteId": note.get("noteId", ""),
        "title": note.get("title", ""),
        "description": note.get("desc", ""),
        "type": "video" if note.get("video") else "image",
        "tags": tags,
        "publishDate": publish_date,
        "author": author,
        "images": images,
        "video": video,
        "stats": stats,
    }


# ─── Image URL Processing ────────────────────────────────────────────────────


def extract_image_token(url: str) -> str:
    """
    Extract image token from XHS CDN URL.
    Aligned with JoeanAmier/XHS-Downloader (10.4k stars):
    url.split('/')[5:] → join('/') → split('!')[0]
    Token may be multi-segment (contains directory prefix).
    """
    if not url:
        return ""

    # Method 1: split("/")[5:] — works for sns-webpic/sns-img format URLs
    parts = url.split("/")
    if len(parts) > 5:
        token = "/".join(parts[5:]).split("!")[0]
        if token:
            return token

    # Method 2: full pathname — works for ci.xiaohongshu.com short-path URLs
    try:
        parsed = urlparse(url)
        segments = [s for s in parsed.path.split("/") if s]
        return "/".join(segments).split("!")[0]
    except Exception:
        return ""


def pick_best_image_url(url_default: str) -> str:
    """Convert XHS image URL to no-watermark original quality."""
    token = extract_image_token(url_default)
    if token:
        return f"https://{SNS_IMG_CDN_DOMAINS[0]}/{token}"
    # Fallback: strip query params
    try:
        parsed = urlparse(url_default)
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    except Exception:
        return url_default


# ─── Video URL Selection ─────────────────────────────────────────────────────


def select_best_video(stream: dict) -> str | None:
    """Select highest resolution video URL. Priority: h265 > h264."""
    candidates = []
    for codec in ["h265", "h264", "av1"]:
        for s in stream.get(codec, []):
            master = s.get("masterUrl", "")
            backups = s.get("backupUrls", [])
            url = master or (backups[0] if backups else "")
            if url:
                w = s.get("width", 0) or 0
                h = s.get("height", 0) or 0
                candidates.append({"url": url, "res": w * h, "codec": codec})

    if not candidates:
        return None

    candidates.sort(key=lambda x: (x["res"], x["codec"] == "h265"), reverse=True)
    return candidates[0]["url"]


# ─── CDN Retry ────────────────────────────────────────────────────────────────


def build_candidate_urls(primary_url: str) -> list[str]:
    """Build fallback CDN URL list for multi-node retry."""
    urls = [primary_url]
    sns_match = re.search(r"sns-img-\w+\.xhscdn\.com", primary_url)
    if sns_match:
        primary_domain = sns_match.group(0)
        for domain in SNS_IMG_CDN_DOMAINS:
            alt = primary_url.replace(primary_domain, domain)
            if alt != primary_url and alt not in urls:
                urls.append(alt)
        # ci.xiaohongshu.com fallback
        token = re.sub(r"^https?://[^/]+/", "", primary_url)
        if token:
            urls.append(f"https://{FALLBACK_CDN}/{token}")
    return urls


# ─── File Download ────────────────────────────────────────────────────────────


def download_file(
    url: str, save_path: Path, session: requests.Session, timeout: int = 30
) -> bool:
    """Download a file with multi-CDN fallback retry."""
    candidates = build_candidate_urls(url)

    for i, candidate_url in enumerate(candidates):
        try:
            resp = session.get(candidate_url, timeout=timeout, stream=True)
            if resp.status_code == 200:
                save_path.parent.mkdir(parents=True, exist_ok=True)
                with open(save_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=8192):
                        f.write(chunk)
                return True
            elif resp.status_code == 429:
                wait = min(2**i, 32)
                print(f"  rate limited, waiting {wait}s...")
                time.sleep(wait)
        except requests.exceptions.Timeout:
            host = urlparse(candidate_url).netloc
            print(f"  timeout: {host}")
        except Exception as e:
            print(f"  error: {e}")

    return False


# ─── Markdown Generation ─────────────────────────────────────────────────────


def generate_markdown(data: dict, include_images: bool = True) -> str:
    """Generate markdown content from structured note data."""
    lines = [f"# {data['title']}", ""]

    # Meta
    lines.append(f"作者: {data['author']['nickname']}")
    lines.append(f"来源: https://www.xiaohongshu.com/explore/{data['noteId']}")
    if data["publishDate"]:
        d = data["publishDate"]
        if len(d) == 8:
            lines.append(f"日期: {d[:4]}-{d[4:6]}-{d[6:8]}")
        else:
            lines.append(f"日期: {d}")
    note_type = "视频" if data.get("video") else "图文"
    lines.append(f"类型: {note_type}")
    if data["tags"]:
        lines.append(f"标签: {' '.join('#' + t for t in data['tags'])}")
    lines.append("")

    # Body
    if data["description"]:
        lines.append(data["description"])
        lines.append("")

    # Image references
    if include_images and data["images"]:
        lines.append("## 图片")
        lines.append("")
        for i, img in enumerate(data["images"], 1):
            ext = guess_extension(img["url"])
            lines.append(f"![{i}]({i}{ext})")
        lines.append("")

    # Stats
    stats = data["stats"]
    lines.append("## 数据")
    lines.append("")
    lines.append("| 指标 | 数量 |")
    lines.append("|------|------|")
    lines.append(f"| 点赞 | {stats['likes']} |")
    lines.append(f"| 收藏 | {stats['collects']} |")
    lines.append(f"| 评论 | {stats['comments']} |")
    lines.append(f"| 分享 | {stats['shares']} |")
    lines.append("")

    return "\n".join(lines)


def guess_extension(url: str) -> str:
    """Guess image file extension from URL."""
    path = urlparse(url).path.lower()
    if ".png" in path:
        return ".png"
    if ".webp" in path:
        return ".webp"
    if ".gif" in path:
        return ".gif"
    return ".jpg"


# ─── Path Sanitization ───────────────────────────────────────────────────────


def sanitize_segment(value: str, max_length: int = 80) -> str:
    """
    Sanitize a path segment for filesystem compatibility.
    Strips Chinese punctuation, illegal chars, Windows reserved names.
    """
    result = value
    # Remove angle brackets
    result = re.sub(r"[<>]", "", result)
    # Replace illegal/problematic chars with underscore
    result = re.sub(r'[":\/\\|?*\x00-\x1f]', "_", result)
    # Replace Chinese punctuation (Chrome downloads API rejects these)
    result = CHINESE_PUNCT.sub("_", result)
    # Collapse .. sequences
    result = re.sub(r"\.{2,}", "_", result)
    # Strip leading/trailing dots
    result = re.sub(r"^\.+", "", result)
    result = re.sub(r"\.+$", "", result)
    # Collapse multiple underscores
    result = re.sub(r"_+", "_", result)
    # Collapse whitespace
    result = re.sub(r"\s+", " ", result)
    result = result.strip(". ")

    # Escape Windows reserved names
    name_part = result.split(".")[0]
    if WINDOWS_RESERVED.match(name_part):
        result = f"_{result}"

    # Truncate
    if len(result) > max_length:
        result = result[:max_length].rstrip("_ .")

    return result or "untitled"


def render_naming_template(template: str, data: dict) -> str:
    """Render directory naming template with note data."""
    result = template
    replacements = {
        "{author}": sanitize_segment(data["author"]["nickname"]),
        "{title}": sanitize_segment(data["title"]),
        "{date}": data["publishDate"],
        "{noteId}": data["noteId"],
    }
    for placeholder, value in replacements.items():
        result = result.replace(placeholder, value)

    # Sanitize each path segment
    segments = [sanitize_segment(s) for s in result.split("/") if s]
    # Limit depth to 4
    if len(segments) > 4:
        head = segments[:3]
        tail = "_".join(segments[3:])
        segments = head + [tail]

    return "/".join(segments) if segments else "untitled"


# ─── Main Download Logic ─────────────────────────────────────────────────────


def download_note(
    url: str,
    output_dir: str = ".",
    cookies: str = "",
    naming: str = "{author}_{title}_{date}",
    skip_images: bool = False,
    skip_video: bool = False,
    skip_text: bool = False,
    skip_live_photo: bool = False,
    proxy: str = "",
) -> dict | None:
    """
    Download a complete XHS note.

    Accepts any XHS URL format: explore links, discovery links,
    xhslink.com short links, or raw share text with embedded URLs.

    Returns structured note data dict on success, None on failure.
    """
    # Normalize: resolve short links, extract from share text
    fetch_url = normalize_url(url)

    note_id = extract_note_id(fetch_url)
    if not note_id:
        print(f"[ERR] Cannot extract note ID: {url}")
        return None

    print(f"Note ID: {note_id}")

    # Setup session
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    if cookies:
        session.headers["Cookie"] = cookies
    if proxy:
        session.proxies = {"http": proxy, "https": proxy}

    # Fetch page — use the full resolved URL (may contain xsec_token
    # which allows cookie-free access via share links)
    print("Fetching page...")

    try:
        resp = session.get(fetch_url, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        print(f"[ERR] Failed to fetch page: {e}")
        return None

    # Parse note data
    raw_note = parse_initial_state(resp.text, note_id)
    if not raw_note:
        # Fallback: try clean explore URL (works with cookies)
        fallback_url = f"https://www.xiaohongshu.com/explore/{note_id}"
        if fallback_url != fetch_url:
            try:
                resp = session.get(fallback_url, timeout=30)
                raw_note = parse_initial_state(resp.text, note_id)
            except Exception:
                pass
    if not raw_note:
        print("[ERR] Failed to parse page data (may need cookies)")
        return None

    data = extract_note_data(raw_note)
    note_type = "video" if data.get("video") else "image"
    print(
        f"  {data['title']} | @{data['author']['nickname']} | {note_type}"
    )
    print(
        f"  {len(data['images'])} images | "
        f"likes:{data['stats']['likes']} collects:{data['stats']['collects']}"
    )

    # Build output directory
    dir_name = render_naming_template(naming, data)
    save_dir = Path(output_dir) / dir_name
    save_dir.mkdir(parents=True, exist_ok=True)

    results = {"images": 0, "video": False, "text": False, "live_photos": 0}

    # Download images
    if not skip_images and data["images"]:
        print(f"\nDownloading {len(data['images'])} images...")
        for i, img in enumerate(data["images"], 1):
            ext = guess_extension(img["url"])
            save_path = save_dir / f"{i}{ext}"
            status = "OK" if download_file(img["url"], save_path, session) else "FAIL"
            print(f"  [{i}/{len(data['images'])}] {save_path.name} ... {status}")
            results["images"] += 1 if status == "OK" else 0
            if i < len(data["images"]):
                time.sleep(0.3)

    # Download LivePhotos (video layer of images that have motion)
    live_count = sum(1 for img in data["images"] if img.get("livePhotoUrl"))
    if not skip_live_photo and live_count > 0:
        print(f"\nDownloading {live_count} LivePhotos...")
        for i, img in enumerate(data["images"], 1):
            live_url = img.get("livePhotoUrl", "")
            if not live_url:
                continue
            save_path = save_dir / f"{i}_live.mov"
            if download_file(live_url, save_path, session, timeout=60):
                print(f"  {save_path.name} ... OK")
                results["live_photos"] += 1
            else:
                print(f"  {save_path.name} ... FAIL")
            time.sleep(0.3)

    # Download video
    if not skip_video and data.get("video") and data["video"].get("url"):
        print("\nDownloading video...")
        video_path = save_dir / "video.mp4"
        if download_file(data["video"]["url"], video_path, session, timeout=120):
            print("  video.mp4 ... OK")
            results["video"] = True
        else:
            print("  video.mp4 ... FAIL")

    # Generate markdown
    if not skip_text:
        print("\nGenerating markdown...")
        md = generate_markdown(data, include_images=not skip_images)
        md_path = save_dir / "note.md"
        md_path.write_text(md, encoding="utf-8")
        print("  note.md ... OK")
        results["text"] = True

    # Summary
    print(f"\n{'=' * 40}")
    print(f"Saved to: {save_dir}")
    print(f"  Images: {results['images']}/{len(data['images'])}")
    if live_count > 0:
        print(f"  Live:   {results['live_photos']}/{live_count}")
    if data.get("video"):
        print(f"  Video:  {'OK' if results['video'] else 'FAIL'}")
    print(f"  Text:   {'OK' if results['text'] else '-'}")

    return data


def _merge_metadata(existing: list, incoming: list) -> list:
    """Merge metadata lists by noteId while preserving first-seen order."""
    merged: dict[str, dict] = {}
    order: list[str] = []

    for item in existing + incoming:
        if not isinstance(item, dict):
            continue
        note_id = item.get("noteId")
        if not note_id:
            continue
        if note_id not in merged:
            order.append(note_id)
        merged[note_id] = item

    return [merged[note_id] for note_id in order]


def _load_existing_metadata(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    return data if isinstance(data, list) else []


# ─── CLI Entry Point ─────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="XHS Note Downloader — 小红书笔记下载器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  %(prog)s https://www.xiaohongshu.com/explore/abc123def456\n"
            "  %(prog)s URL1 URL2 URL3 -o ./downloads\n"
            '  %(prog)s URL -c "a1=xxx; webId=yyy"\n'
            '  %(prog)s URL --naming "{date}_{author}_{title}"\n'
        ),
    )
    parser.add_argument("urls", nargs="+", help="Note URLs (support multiple)")
    default_output = str(DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "-o", "--output", default=default_output,
        help=f"Output directory (default: {default_output})",
    )
    parser.add_argument("-c", "--cookies", default="", help="Cookie string")
    parser.add_argument("--cookie-file", help="Path to cookie file")
    parser.add_argument(
        "--naming",
        default="{author}_{title}_{date}",
        help="Directory naming template (default: {author}_{title}_{date})",
    )
    parser.add_argument("--no-images", action="store_true", help="Skip images")
    parser.add_argument("--no-video", action="store_true", help="Skip video")
    parser.add_argument("--no-text", action="store_true", help="Skip markdown")
    parser.add_argument("--no-live-photo", action="store_true", help="Skip LivePhoto")
    parser.add_argument(
        "--proxy", default="", help="HTTP/SOCKS proxy (e.g. http://127.0.0.1:7890)"
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Delay between notes in seconds (default: 2)",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON metadata")

    args = parser.parse_args()

    # Load cookies
    cookies = args.cookies
    if args.cookie_file:
        cookie_path = Path(args.cookie_file)
        if cookie_path.exists():
            cookies = cookie_path.read_text().strip()
        else:
            print(f"[WARN] Cookie file not found: {args.cookie_file}")

    # Download each note
    success = 0
    all_data = []
    for i, url in enumerate(args.urls):
        if i > 0:
            print(f"\nWaiting {args.delay}s...\n")
            time.sleep(args.delay)

        print(f"{'=' * 40}")
        print(f"[{i + 1}/{len(args.urls)}] {url}")
        print(f"{'=' * 40}")

        data = download_note(
            url,
            args.output,
            cookies,
            args.naming,
            args.no_images,
            args.no_video,
            args.no_text,
            args.no_live_photo,
            args.proxy,
        )
        if data:
            success += 1
            all_data.append(data)

    print(f"\nDone: {success}/{len(args.urls)} notes downloaded")

    if args.json and all_data:
        json_path = Path(args.output) / "metadata.json"
        metadata = _merge_metadata(_load_existing_metadata(json_path), all_data)
        json_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"Metadata saved to: {json_path}")

    return 0 if success == len(args.urls) else 1


if __name__ == "__main__":
    sys.exit(main())
