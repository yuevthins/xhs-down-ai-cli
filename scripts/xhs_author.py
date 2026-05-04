#!/usr/bin/env python3
"""
XHS Author Downloader — 小红书博主批量下载器

Collects all note URLs from a blogger's profile page via browser automation,
then batch-downloads them using xhs_download.py.

Requires: agent-browser CLI (for profile scraping), requests (for downloading)

Usage:
    # Collect + download all notes from a blogger
    python3 xhs_author.py "https://xhslink.com/m/xxx" -c "a1=xxx; webId=yyy"

    # List only (no download)
    python3 xhs_author.py "https://www.xiaohongshu.com/user/profile/xxx" --list-only

    # Video only
    python3 xhs_author.py "https://xhslink.com/m/xxx" --video-only -c "a1=xxx"

    # Resume from saved JSON
    python3 xhs_author.py --resume /path/to/author-notes.json -c "a1=xxx"
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from xhs_paths import DEFAULT_OUTPUT_DIR

SCRIPT_DIR = Path(__file__).parent
XHS_DOWNLOAD_SCRIPT = SCRIPT_DIR / "xhs_download.py"

SESSION_NAME = "xhs-author"


# ─── Browser Automation ─────────────────────────────────────────────────────


def run_browser(cmd: str, timeout: int = 30) -> str:
    """Run an agent-browser command and return stdout."""
    full_cmd = f"agent-browser --session {SESSION_NAME} --auto-connect {cmd}"
    try:
        result = subprocess.run(
            full_cmd, shell=True, capture_output=True, text=True, timeout=timeout
        )
        return result.stdout.strip()
    except subprocess.TimeoutExpired:
        return ""


def open_profile(url: str) -> bool:
    """Open a profile URL in the browser. Returns True on success."""
    result = run_browser(f'open "{url}"', timeout=30)
    if not result:
        return False
    # Wait for page load
    run_browser("wait --load networkidle", timeout=15)
    run_browser("wait 2000", timeout=10)
    return True


def scroll_and_collect(max_scrolls: int = 100, scroll_delay: float = 1.8) -> list:
    """Scroll the profile page and collect all note IDs + xsec_tokens."""
    js = f"""
(async () => {{
  const delay = ms => new Promise(r => setTimeout(r, ms));
  const allNotes = {{}};

  window.scrollTo(0, 0);
  await delay(1000);

  function collectFromDOM() {{
    const links = document.querySelectorAll('section.note-item a');
    for (const a of links) {{
      const href = a.getAttribute('href') || '';
      const absoluteHref = href.startsWith('http') ? href : new URL(href, location.origin).href;
      const exploreMatch = href.match(/\\/explore\\/([a-f0-9]{{24}})/);
      if (exploreMatch) {{
        allNotes[exploreMatch[1]] = allNotes[exploreMatch[1]] || {{ id: exploreMatch[1] }};
        allNotes[exploreMatch[1]].href = absoluteHref;
      }}
      const tokenMatch = href.match(/\\/([a-f0-9]{{24}})\\?xsec_token=([^&]+)/);
      if (tokenMatch) {{
        allNotes[tokenMatch[1]] = allNotes[tokenMatch[1]] || {{ id: tokenMatch[1] }};
        allNotes[tokenMatch[1]].xsec_token = tokenMatch[2];
        allNotes[tokenMatch[1]].href = absoluteHref;
      }}
    }}
  }}

  collectFromDOM();
  let stableCount = 0;
  let prevTotal = Object.keys(allNotes).length;

  for (let i = 0; i < {max_scrolls}; i++) {{
    window.scrollTo(0, document.body.scrollHeight);
    await delay({int(scroll_delay * 1000)});
    collectFromDOM();

    const currentTotal = Object.keys(allNotes).length;
    if (currentTotal === prevTotal) {{
      stableCount++;
      if (stableCount >= 4) break;
    }} else {{
      stableCount = 0;
    }}
    prevTotal = currentTotal;
  }}

  return JSON.stringify({{
    totalCollected: Object.keys(allNotes).length,
    scrollRounds: i + 1,
    notes: Object.values(allNotes)
  }});
}})()
""".strip()

    # Write JS to temp file to avoid shell escaping issues
    js_file = Path("/tmp/xhs-scroll-collect.js")
    js_file.write_text(js)

    result = run_browser(f"eval --stdin < {js_file}", timeout=300)
    js_file.unlink(missing_ok=True)

    # Parse the result - agent-browser wraps in quotes
    try:
        # Remove outer quotes if present
        if result.startswith('"') and result.endswith('"'):
            result = json.loads(result)
        data = json.loads(result)
        return data.get("notes", [])
    except (json.JSONDecodeError, TypeError):
        print(f"[ERR] Failed to parse browser output: {result[:200]}")
        return []


def get_author_info() -> dict:
    """Extract author info from the current profile page."""
    js = """
(() => {
  const nickname = document.querySelector('.user-name')?.textContent?.trim() || '';
  const userId = window.location.pathname.match(/profile\\/([a-f0-9]+)/)?.[1] || '';
  const desc = document.querySelector('.user-desc')?.textContent?.trim() || '';
  return JSON.stringify({ nickname, userId, desc });
})()
""".strip()

    js_file = Path("/tmp/xhs-author-info.js")
    js_file.write_text(js)
    result = run_browser(f"eval --stdin < {js_file}", timeout=10)
    js_file.unlink(missing_ok=True)

    try:
        if result.startswith('"') and result.endswith('"'):
            result = json.loads(result)
        return json.loads(result)
    except (json.JSONDecodeError, TypeError):
        return {"nickname": "unknown", "userId": "", "desc": ""}


def _extract_cookies_from_browser() -> str:
    """Extract xiaohongshu.com cookies from agent-browser session state."""
    state_file = Path("/tmp/xhs-cookies-auto.json")
    cmd = (
        f"agent-browser --session {SESSION_NAME} --auto-connect "
        f"state save {state_file}"
    )
    try:
        subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        print("[WARN] Timed out saving browser state")
        return ""

    if not state_file.exists():
        print("[WARN] Browser state file not created")
        return ""

    try:
        data = json.loads(state_file.read_text())
        all_cookies = data.get("cookies", [])
        xhs_cookies = [
            c for c in all_cookies
            if "xiaohongshu.com" in c.get("domain", "")
        ]
        if not xhs_cookies:
            print("[WARN] No xiaohongshu.com cookies found in browser state")
            return ""
        cookie_str = "; ".join(f"{c['name']}={c['value']}" for c in xhs_cookies)
        print(f"[INFO] Extracted {len(xhs_cookies)} cookies from browser")
        return cookie_str
    except (json.JSONDecodeError, KeyError) as e:
        print(f"[WARN] Failed to parse browser state: {e}")
        return ""
    finally:
        state_file.unlink(missing_ok=True)


# ─── Note Processing ────────────────────────────────────────────────────────


_NOTE_ID_RE = re.compile(r"[a-f0-9]{24}")
_NOTE_URL_ID_RE = re.compile(
    r"(?:/explore/|/discovery/item/|/user/profile/[^/?#]+/)([a-f0-9]{24})"
)


def _absolute_xhs_url(href: str) -> str:
    if href.startswith("http"):
        return href
    if href.startswith("/"):
        return f"https://www.xiaohongshu.com{href}"
    return href


def _note_id_from_url(url: str) -> str:
    m = _NOTE_URL_ID_RE.search(url)
    if m:
        return m.group(1)
    matches = _NOTE_ID_RE.findall(url)
    return matches[-1] if matches else ""


def build_urls(notes: list) -> list:
    """Build full download URLs with xsec_token.

    Prefer the exact href collected from the profile page. Some profile-card
    links are parseable only in /user/profile/<user>/<note> form, while the
    reconstructed /explore/<note> URL returns an empty shell page.
    """
    urls = []
    for n in notes:
        href = (n.get("href") or "").strip()
        if href and _note_id_from_url(href):
            urls.append(_absolute_xhs_url(href))
            continue

        token = n.get("xsec_token", "")
        url = f"https://www.xiaohongshu.com/explore/{n['id']}"
        if token:
            url += f"?xsec_token={token}&xsec_source=pc_user"
        urls.append(url)
    return urls


def filter_downloaded(urls: list, output_dir: str) -> list:
    """Remove URLs whose noteId already has a directory in output_dir."""
    out = Path(output_dir)
    if not out.is_dir():
        return urls

    existing_ids: set[str] = set()
    for child in out.iterdir():
        if not child.is_dir():
            continue

        m = _NOTE_ID_RE.search(child.name)
        if m:
            existing_ids.add(m.group())
            continue

        note_md = child / "note.md"
        if note_md.exists():
            try:
                m = _NOTE_ID_RE.search(note_md.read_text(encoding="utf-8"))
            except UnicodeDecodeError:
                m = None
            if m:
                existing_ids.add(m.group())

    if not existing_ids:
        return urls

    filtered = []
    skipped = 0
    for url in urls:
        note_id = _note_id_from_url(url)
        if note_id and note_id in existing_ids:
            skipped += 1
        else:
            filtered.append(url)

    if skipped:
        print(f"Skipped {skipped} already-downloaded notes (use --force to re-download)")
    return filtered


def _load_metadata(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    return data if isinstance(data, list) else []


def _merge_metadata(existing: list, incoming: list) -> list:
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


# ─── Batch Download ─────────────────────────────────────────────────────────


def batch_download(
    urls: list,
    output_dir: str,
    cookies: str = "",
    delay: float = 2.0,
    skip_images: bool = False,
    skip_video: bool = False,
    proxy: str = "",
    batch_size: int = 50,
) -> dict:
    """Download notes in batches using xhs_download.py."""
    total = len(urls)
    success = 0
    failed = []
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    metadata_path = output_path / "metadata.json"
    merged_metadata = _load_metadata(metadata_path)

    for batch_start in range(0, total, batch_size):
        batch = urls[batch_start : batch_start + batch_size]
        batch_num = batch_start // batch_size + 1
        total_batches = (total + batch_size - 1) // batch_size

        print(f"\n{'=' * 50}")
        print(
            f"Batch {batch_num}/{total_batches} "
            f"({batch_start + 1}-{min(batch_start + len(batch), total)}/{total})"
        )
        print(f"{'=' * 50}")

        cmd = [
            sys.executable,
            str(XHS_DOWNLOAD_SCRIPT),
            *batch,
            "-o", output_dir,
            "--delay", str(delay),
            "--json",
            "--naming", "{author}_{noteId}_{date}",
        ]
        if cookies:
            cmd.extend(["-c", cookies])
        if skip_images:
            cmd.append("--no-images")
        if skip_video:
            cmd.append("--no-video")
        if proxy:
            cmd.extend(["--proxy", proxy])

        metadata_path.unlink(missing_ok=True)
        try:
            result = subprocess.run(cmd, timeout=batch_size * 60)
            batch_metadata = _load_metadata(metadata_path)
            batch_success_ids = {m["noteId"] for m in batch_metadata if m.get("noteId")}
            merged_metadata = _merge_metadata(merged_metadata, batch_metadata)
            metadata_path.write_text(
                json.dumps(merged_metadata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            batch_success = [
                url for url in batch if _note_id_from_url(url) in batch_success_ids
            ]
            success += len(batch_success)

            batch_failed = [
                url for url in batch if _note_id_from_url(url) not in batch_success_ids
            ]
            if result.returncode != 0 or batch_failed:
                failed.extend(batch_failed)
        except subprocess.TimeoutExpired:
            print(f"[WARN] Batch {batch_num} timed out")
            failed.extend(batch)
            metadata_path.write_text(
                json.dumps(merged_metadata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    return {"total": total, "success": success, "failed": failed}


# ─── CLI ────────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="XHS Author Downloader — 小红书博主批量下载器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            '  %(prog)s "https://xhslink.com/m/xxx" -c "a1=xxx; webId=yyy"\n'
            '  %(prog)s "https://www.xiaohongshu.com/user/profile/xxx" --list-only\n'
            '  %(prog)s "https://xhslink.com/m/xxx" --video-only -c "a1=xxx"\n'
            "  %(prog)s --resume author-notes.json -c cookies.txt\n"
        ),
    )
    parser.add_argument("url", nargs="?", help="Profile URL or share link")
    parser.add_argument(
        "--resume", help="Resume from a saved author-notes.json file"
    )
    parser.add_argument(
        "-o",
        "--output",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Output directory",
    )
    parser.add_argument("-c", "--cookies", default="", help="Cookie string")
    parser.add_argument("--cookie-file", help="Path to cookie file")
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="Only list notes, don't download",
    )
    parser.add_argument(
        "--video-only",
        action="store_true",
        help="Only download video notes (skip image-only)",
    )
    parser.add_argument(
        "--no-images",
        action="store_true",
        help="Skip image downloads (text + video only)",
    )
    parser.add_argument(
        "--no-video",
        action="store_true",
        help="Skip video downloads",
    )
    parser.add_argument(
        "--max",
        type=int,
        default=0,
        help="Max notes to collect (0 = all)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Delay between downloads in seconds",
    )
    parser.add_argument("--proxy", default="", help="HTTP/SOCKS proxy")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download notes even if already present in output dir",
    )
    parser.add_argument(
        "--cookie-from-browser",
        action="store_true",
        help="Auto-extract cookies from agent-browser session",
    )
    parser.add_argument(
        "--scroll-delay",
        type=float,
        default=1.8,
        help="Delay between scrolls during collection (seconds)",
    )

    args = parser.parse_args()

    if not args.url and not args.resume:
        parser.error("Provide a profile URL or --resume with a JSON file")

    # Load cookies
    cookies = args.cookies
    if args.cookie_file:
        cookie_path = Path(args.cookie_file)
        if cookie_path.exists():
            cookies = cookie_path.read_text().strip()
    if args.cookie_from_browser and not cookies:
        cookies = _extract_cookies_from_browser()

    # ── Resume mode ──
    if args.resume:
        resume_path = Path(args.resume)
        if not resume_path.exists():
            print(f"[ERR] File not found: {args.resume}")
            return 1

        with open(resume_path) as f:
            data = json.load(f)

        notes = data.get("notes", [])
        urls = data.get("urls", [])
        author = data.get("author", "unknown")

        if notes and any(n.get("href") for n in notes):
            urls = build_urls(notes)
        elif not urls:
            urls = build_urls(notes)

        print(f"Resuming: {len(urls)} notes from {author}")

    # ── Collection mode ──
    else:
        print(f"Opening profile: {args.url}")
        if not open_profile(args.url):
            print("[ERR] Failed to open profile page")
            return 1

        # Get author info
        author_info = get_author_info()
        author = author_info.get("nickname", "unknown")
        user_id = author_info.get("userId", "")
        print(f"Author: {author} ({user_id})")

        # Scroll and collect
        max_scrolls = 100 if args.max == 0 else (args.max // 30 + 5)
        est_seconds = int(max_scrolls * args.scroll_delay) + 1
        print(f"\nScrolling to collect notes (up to {max_scrolls} rounds, ~{est_seconds}s max)...")
        notes = scroll_and_collect(
            max_scrolls=max_scrolls, scroll_delay=args.scroll_delay
        )

        if not notes:
            print("[ERR] No notes collected. The page may not have loaded properly.")
            print("Tip: Make sure you're logged in and the profile page shows notes.")
            return 1

        # Apply max limit
        if args.max > 0:
            notes = notes[: args.max]

        urls = build_urls(notes)
        print(f"\nCollected: {len(notes)} notes")

        # Save collection
        save_data = {
            "author": author,
            "userId": user_id,
            "totalNotes": len(notes),
            "notes": notes,
            "urls": urls,
        }
        save_path = Path(args.output) / author
        save_path.mkdir(parents=True, exist_ok=True)
        json_path = save_path / "author-notes.json"
        json_path.write_text(
            json.dumps(save_data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"Saved note list: {json_path}")

    # ── List only ──
    if args.list_only:
        print(f"\n{'=' * 50}")
        print(f"Author: {author}")
        print(f"Total notes: {len(notes)}")
        print(f"{'=' * 50}")
        for i, n in enumerate(notes, 1):
            print(f"  [{i:3d}] {n['id']}")
        print(f"\nURLs saved to: {args.resume if args.resume else json_path}")
        return 0

    # ── Download ──
    output_dir = str(Path(args.output) / author) if not args.resume else args.output

    if not args.force:
        urls = filter_downloaded(urls, output_dir)
        if not urls:
            print("All notes already downloaded. Use --force to re-download.")
            return 0

    print(f"\nStarting batch download: {len(urls)} notes → {output_dir}")

    result = batch_download(
        urls=urls,
        output_dir=output_dir,
        cookies=cookies,
        delay=args.delay,
        skip_images=args.no_images or args.video_only,
        skip_video=args.no_video,
        proxy=args.proxy,
    )

    print(f"\n{'=' * 50}")
    print(f"DONE: {result['success']}/{result['total']} notes downloaded")
    if result["failed"]:
        print(f"Failed: {len(result['failed'])} notes")
    print(f"Output: {output_dir}")

    return 0 if not result["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
