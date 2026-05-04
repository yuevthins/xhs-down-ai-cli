from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import requests


from xhs_paths import DEFAULT_OUTPUT_DIR


DEFAULT_ROOT = DEFAULT_OUTPUT_DIR
SESSION = "xhs-author"


def run_browser(args: list[str], timeout: int = 60) -> str:
    cmd = ["agent-browser", "--session", SESSION, "--auto-connect", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    return proc.stdout.strip()


def eval_js(js: str, timeout: int = 300):
    out = run_browser(["eval", js], timeout=timeout)
    if out.startswith('"') and out.endswith('"'):
        out = json.loads(out)
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return out


def safe_name(text: str, limit: int = 72) -> str:
    text = re.sub(r"\s+", "-", text.strip())
    text = re.sub(r"[\\/:*?\"<>|#%&{}$!@`'=+~，。！？、；：（）【】《》]", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return (text or "untitled")[:limit]


def extension_from_response(url: str, content_type: str) -> str:
    content_type = content_type.split(";", 1)[0].lower()
    if content_type in {"image/jpeg", "image/jpg"}:
        return ".jpg"
    if content_type == "image/png":
        return ".png"
    if content_type == "image/webp":
        return ".webp"
    if content_type == "image/gif":
        return ".gif"
    suffix = Path(urlparse(url).path).suffix
    return suffix if suffix and len(suffix) <= 6 else ".jpg"


def collect_covers(url: str, max_rounds: int, delay: float) -> dict:
    run_browser(["open", url], timeout=60)
    run_browser(["wait", "--load", "networkidle"], timeout=20)
    run_browser(["wait", "2000"], timeout=10)

    js = f"""
(async () => {{
  const delay = ms => new Promise(r => setTimeout(r, ms));
  const notes = {{}};
  const abs = href => href ? new URL(href, location.origin).href : "";
  const noteIdFrom = href => {{
    const m = (href || "").match(/([a-f0-9]{{24}})(?:\\?|$)/);
    return m ? m[1] : "";
  }};
  function titleFrom(el) {{
    const titleEl = el.querySelector('.title span, .title, .footer .title, span');
    return titleEl ? titleEl.textContent.trim() : "";
  }}
  function collect() {{
    for (const el of document.querySelectorAll('section.note-item')) {{
      const coverA = el.querySelector('a.cover') || el.querySelector('a[href*="/user/profile/"]') || el.querySelector('a[href*="/explore/"]');
      const hiddenA = el.querySelector('a[href*="/explore/"]');
      const href = abs((coverA && coverA.getAttribute('href')) || (hiddenA && hiddenA.getAttribute('href')) || "");
      const noteId = noteIdFrom(href) || noteIdFrom(hiddenA ? hiddenA.getAttribute('href') : "");
      const img = (coverA && coverA.querySelector('img')) || el.querySelector('a.cover img') || el.querySelector('img[data-xhs-img]');
      const coverUrl = img ? (img.currentSrc || img.src || img.getAttribute('src') || "") : "";
      if (!coverUrl || coverUrl.startsWith('data:')) continue;
      const key = noteId || coverUrl;
      notes[key] = {{
        noteId,
        href,
        title: titleFrom(el),
        coverUrl,
        cardIndex: Number(el.getAttribute('data-index') || -1),
        dataWidth: el.getAttribute('data-width') || "",
        dataHeight: el.getAttribute('data-height') || ""
      }};
    }}
  }}

  window.scrollTo(0, 0);
  await delay(1200);
  let stable = 0;
  let prevCount = 0;
  let prevY = -1;
  let rounds = 0;
  for (rounds = 0; rounds < {max_rounds}; rounds++) {{
    collect();
    window.scrollTo(0, document.body.scrollHeight);
    await delay({int(delay * 1000)});
    collect();
    const count = Object.keys(notes).length;
    const y = Math.round(window.scrollY);
    if (count === prevCount && y === prevY) {{
      stable++;
      if (stable >= 5) break;
    }} else {{
      stable = 0;
    }}
    prevCount = count;
    prevY = y;
  }}
  collect();
  return JSON.stringify({{
    pageTitle: document.title,
    resolvedUrl: location.href,
    rounds,
    count: Object.keys(notes).length,
    covers: Object.values(notes).sort((a, b) => (a.cardIndex ?? 9999) - (b.cardIndex ?? 9999))
  }});
}})()
""".strip()
    return eval_js(js, timeout=max(300, int(max_rounds * delay + 60)))


def download_covers(data: dict, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Referer": data.get("resolvedUrl") or "https://www.xiaohongshu.com/",
            "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        }
    )

    items = []
    for index, item in enumerate(data.get("covers", []), start=1):
        note_id = item.get("noteId") or f"noid-{index:03d}"
        title_part = safe_name(item.get("title") or note_id, limit=48)
        prefix = f"{index:03d}_{note_id}_{title_part}"
        url = item["coverUrl"]
        record = dict(item)
        try:
            resp = session.get(url, timeout=30)
            resp.raise_for_status()
            ext = extension_from_response(url, resp.headers.get("content-type", ""))
            file_path = output_dir / f"{prefix}{ext}"
            file_path.write_bytes(resp.content)
            record.update(
                {
                    "file": str(file_path),
                    "bytes": len(resp.content),
                    "contentType": resp.headers.get("content-type", ""),
                    "status": "downloaded",
                }
            )
        except Exception as exc:
            record.update({"file": "", "bytes": 0, "status": "failed", "error": str(exc)})
        items.append(record)

    manifest = {
        "profileInput": data.get("profileInput"),
        "resolvedUrl": data.get("resolvedUrl"),
        "pageTitle": data.get("pageTitle"),
        "collectedCount": len(data.get("covers", [])),
        "downloadedCount": sum(1 for item in items if item["status"] == "downloaded"),
        "failedCount": sum(1 for item in items if item["status"] != "downloaded"),
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "items": items,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# XHS profile cover download",
        "",
        f"- profile: {manifest['resolvedUrl']}",
        f"- collected: {manifest['collectedCount']}",
        f"- downloaded: {manifest['downloadedCount']}",
        f"- failed: {manifest['failedCount']}",
        "",
        "See `manifest.json` for source URLs and file mapping.",
        "",
    ]
    (output_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("-o", "--output", default="")
    parser.add_argument("--max-rounds", type=int, default=120)
    parser.add_argument("--delay", type=float, default=1.2)
    args = parser.parse_args()

    slug = safe_name((urlparse(args.url).netloc or "xhs-profile") + "-covers-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    output_dir = Path(args.output) if args.output else DEFAULT_ROOT / slug
    data = collect_covers(args.url, args.max_rounds, args.delay)
    if not isinstance(data, dict):
        print(json.dumps({"error": "bad_browser_result", "data": data}, ensure_ascii=False))
        return 1
    data["profileInput"] = args.url
    manifest = download_covers(data, output_dir)
    print(json.dumps({"outputDir": str(output_dir), **manifest}, ensure_ascii=False, indent=2))
    return 0 if manifest["failedCount"] == 0 and manifest["downloadedCount"] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
