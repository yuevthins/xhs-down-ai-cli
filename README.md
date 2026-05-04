# xhs-down-ai-cli

Xiaohongshu / RED downloader skill for AI CLI agents.

It packages one deterministic downloader surface plus adapters for:

- OpenAI Codex / ChatGPT Skills (`skills/xhs-down`)
- Claude Code skills (`skills/xhs-down`)
- Gemini CLI extensions (`adapters/gemini-cli`)
- Plain terminal usage (`scripts/`)

The core scripts can download:

- single note text, images, live photos, and videos
- author profile note lists and batch note media
- author profile cover images only, with `manifest.json` evidence

## Rebuild brief

This first release is intentionally a working package, not the final lightweight architecture. If you want to ask ChatGPT or another agent to rebuild a simpler v2, start with:

- `docs/CHATGPT_REBUILD_BRIEF.md`

For upload-ready handoff material, use:

- `handoff/chatgpt-rebuild-pack/`
- `dist/xhs-down-ai-cli-chatgpt-rebuild-pack.zip`
- `dist/SHA256SUMS`

## Quick install

### Codex

Inside Codex:

```text
$skill-installer install https://github.com/yuevthins/xhs-down-ai-cli/tree/main/skills/xhs-down
```

Then restart Codex.

Manual project install:

```bash
mkdir -p .codex/skills
curl -L https://github.com/yuevthins/xhs-down-ai-cli/archive/refs/heads/main.tar.gz \
  | tar -xz --strip-components=2 -C .codex/skills xhs-down-ai-cli-main/skills/xhs-down
```

### Claude Code

Personal install:

```bash
mkdir -p ~/.claude/skills
curl -L https://github.com/yuevthins/xhs-down-ai-cli/archive/refs/heads/main.tar.gz \
  | tar -xz --strip-components=2 -C ~/.claude/skills xhs-down-ai-cli-main/skills/xhs-down
```

Project install:

```bash
mkdir -p .claude/skills
curl -L https://github.com/yuevthins/xhs-down-ai-cli/archive/refs/heads/main.tar.gz \
  | tar -xz --strip-components=2 -C .claude/skills xhs-down-ai-cli-main/skills/xhs-down
```

Restart Claude Code after installing.

### Gemini CLI

```bash
gemini extensions install https://github.com/yuevthins/xhs-down-ai-cli
```

Restart Gemini CLI, then use:

```text
/xhs-covers https://xhslink.com/m/...
/xhs-down https://www.xiaohongshu.com/explore/...
```

### Plain terminal

```bash
git clone https://github.com/yuevthins/xhs-down-ai-cli.git
cd xhs-down-ai-cli
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python3 scripts/xhs_profile_covers.py "https://xhslink.com/m/..."
```

## Output directory

By default, files are written to `./xhs-download`.

Override with:

```bash
export XHS_OUTPUT_DIR="$HOME/Downloads/xhs-download"
```

`XHS_DOWNLOAD_DIR` is also supported for compatibility.

## Common commands

Download one note:

```bash
python3 scripts/xhs_download.py "https://www.xiaohongshu.com/explore/<note_id>"
```

Collect an author profile list:

```bash
python3 scripts/xhs_author.py "https://xhslink.com/m/..." --list-only
```

Download profile cover images only:

```bash
python3 scripts/xhs_profile_covers.py "https://xhslink.com/m/..."
```

Resume an author batch:

```bash
python3 scripts/xhs_author.py --resume ./xhs-download/<author>/author-notes.json
```

## Evidence contract

For profile cover downloads, success requires:

- `manifest.json` exists
- `collectedCount > 0`
- `downloadedCount == collectedCount`
- `failedCount == 0`
- every listed file exists and has non-zero bytes

Run:

```bash
python3 scripts/validate_manifest.py ./xhs-download/<profile>/manifest.json
```

## Requirements

- Python 3.9+
- `requests`
- `agent-browser` for profile collection and profile cover scraping
- optional: Downie 4 for video/page handoff on macOS

## Safety

This repository does not include cookies, browser profiles, downloaded media, or private output paths.

Use only for content you are allowed to archive. Respect platform rules and creator rights.
