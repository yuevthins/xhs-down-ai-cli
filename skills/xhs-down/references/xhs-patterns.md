# XHS Technical Patterns Reference

Technical patterns extracted from the xhs-down Chrome extension project for integrating XHS download capabilities into other tools.

## 1. __INITIAL_STATE__ Parsing

XHS server-renders note data into a script tag. The JSON is embedded as:

```
window.__INITIAL_STATE__ = { ... }
```

### Extraction regex (Python)
```python
match = re.search(r"__INITIAL_STATE__\s*=\s*(\{.+\})", html, re.DOTALL)
raw = match.group(1)
raw = re.sub(r"\bundefined\b", "null", raw)  # JS → JSON
state = json.loads(raw)
```

### Navigation path
```
state.note.noteDetailMap[noteId].note
```

Fields in `note`:
- `title`, `desc` (description), `noteId`
- `tagList[].name`
- `time` (unix timestamp ms)
- `type`: presence of `video` key determines type
- `user.userId`, `user.nickname`, `user.avatar`
- `imageList[]`: `urlDefault`, `width`, `height`, `stream.h264[0].masterUrl` (live photo)
- `video.media.stream.h265[]`, `video.media.stream.h264[]`
- `interactInfo.likedCount`, `.collectedCount`, `.commentCount`, `.shareCount`

## 2. Image Token Extraction (No Watermark)

Aligned with [JoeanAmier/XHS-Downloader](https://github.com/JoeanAmier/XHS-Downloader) (10.4k stars).

### Algorithm
```
url = "http://sns-webpic-qc.xhscdn.com/202503/10/abc123/hash!nd_dft_wgth_webp_3"
parts = url.split("/")
token = "/".join(parts[5:]).split("!")[0]
# token = "abc123/hash"
# Token can be multi-segment — never take only the last segment
```

### Reconstruct no-watermark URL
```
f"https://sns-img-bd.xhscdn.com/{token}"
```

### Fallback for short-path URLs (ci.xiaohongshu.com)
```python
parsed = urlparse(url)
segments = [s for s in parsed.path.split("/") if s]
token = "/".join(segments).split("!")[0]
```

## 3. Video Stream Selection

### Priority: h265 > h264, highest resolution first

```python
streams = video["media"]["stream"]
candidates = []
for codec in ["h265", "h264"]:
    for s in streams.get(codec, []):
        url = s.get("masterUrl") or (s.get("backupUrls") or [None])[0]
        if url:
            candidates.append({
                "url": url,
                "res": s.get("width", 0) * s.get("height", 0),
            })

candidates.sort(key=lambda x: x["res"], reverse=True)
best_url = candidates[0]["url"] if candidates else video.get("url", "")
```

## 4. CDN Domain Pool

### Image CDN (all interchangeable for same token)
| Domain | Region |
|--------|--------|
| `sns-img-bd.xhscdn.com` | Primary |
| `sns-img-hw.xhscdn.com` | Huawei |
| `sns-img-qc.xhscdn.com` | Qiniu |
| `sns-img-ws.xhscdn.com` | Wangsu |
| `sns-img-al.xhscdn.com` | Alibaba |
| `sns-img-ak.xhscdn.com` | Akamai |
| `ci.xiaohongshu.com` | Fallback (supports imageView2) |

### Video CDN
| Domain | Type |
|--------|------|
| `sns-video-bd.xhscdn.com` | Video primary |
| `sns-video-hw.xhscdn.com` | Video backup |

### Retry strategy
```
1. Try primary URL
2. For each alternate CDN domain: replace hostname, try
3. ci.xiaohongshu.com fallback: strip hostname, prepend fallback domain
4. Timeout per attempt: 15s
5. Backoff between retries: 1s
6. On HTTP 429: exponential backoff (2^attempt, cap 32s)
```

## 5. Path Sanitization

Chrome downloads API silently rejects filenames with Chinese punctuation.

### Characters to strip/replace
```python
# Remove completely
r"[<>]"

# Replace with underscore
r'[":\/\\|?*\x00-\x1f]'

# Chinese punctuation (CRITICAL — Chrome downloads API rejects these)
r"[，。；：！？、''""【】《》…—～·（）\[\]{}()]"

# Collapse sequences
r"\.{2,}" → "_"    # double dots
r"_+"     → "_"    # multiple underscores
```

### Limits
- Segment max length: 80 chars
- Path max depth: 4 levels
- Windows reserved names: CON, PRN, AUX, NUL, COM1-9, LPT1-9

## 6. Markdown Format

```markdown
# {title}

作者: {nickname}
来源: https://www.xiaohongshu.com/explore/{noteId}
日期: {YYYY-MM-DD}
类型: 图文/视频
标签: #tag1 #tag2

{description}

## 图片
![1](1.jpg)
![2](2.png)

## 数据
| 指标 | 数量 |
|------|------|
| 点赞 | {likes} |
| 收藏 | {collects} |
| 评论 | {comments} |
| 分享 | {shares} |
```

Image refs use `{index}{ext}` format matching actual downloaded filenames (flat, no subdirectory).

## 7. File Naming Convention

```
{directory}/
├── 1.jpg         # Images numbered from 1
├── 2.png
├── video.mp4     # Always "video.mp4"
└── note.md       # Always "note.md"
```

Directory naming templates:
- `{author}_{title}_{date}` (default)
- `{date}_{author}_{title}`
- `{title}_{author}`
- `{noteId}`

## 8. URL Patterns

### Note URL regex
```python
XHS_NOTE_URL_PATTERN = r"xiaohongshu\.com/(?:explore|discovery/item)/([a-f0-9]{24})"
```

Note IDs are always 24-character lowercase hex strings.

## 9. Rate Limiting

| Context | Delay | Strategy |
|---------|-------|----------|
| Between images in a note | 300ms | Fixed |
| Between notes (batch) | 750ms-2s | Configurable |
| On HTTP 429 | 2^n * base | Exponential backoff, cap 16x |
| Video per minute | 5 | Future enforcement |
| Image per minute | 10 | Future enforcement |
