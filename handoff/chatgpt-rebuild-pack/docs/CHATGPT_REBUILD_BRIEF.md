# ChatGPT 重构说明书：把 xhs-down-ai-cli 重构成省事版

这份文档是给 ChatGPT / 其他 AI 直接读取后重构项目用的。目标不是解释“怎么使用”，而是把当前项目的框架、运行逻辑、方案取舍、已验证事实、现有障碍和重构目标讲清楚，让新的实现可以更轻、更稳定、更少维护成本。

当前仓库：

```text
https://github.com/yuevthins/xhs-down-ai-cli
```

当前版本目标：

```text
把小红书 / RED 下载能力打包成可被 Codex、Claude Code、Gemini CLI 和普通终端复用的 AI CLI skill。
```

现实判断：

```text
当前版本可以跑通，但太重、太重复、太依赖 agent-browser 的命令行为；更像一次“能用的打包版”，不适合长期维护。
```

## 1. 版本历史和决策记录

### v0：本机临时下载能力

最早的能力不是 GitHub 项目，而是本机 skill：

```text
~/.codex/skills/xhs-down
~/.codex/skills/xhs-app-comments
```

当时主要解决两个问题：

1. 小红书下载文件默认落到用户真实资料目录。
2. 用户给真实小红书链接时，AI 必须实际落盘文件，而不是只解释流程。

重要经验：

- `xhs-down` 和 `xhs-app-comments` 是两层：前者负责真实下载，后者偏 App 可见截图/评论导出。
- 下载目录不能只在一个脚本里改，要在路径 helper 和 skill 文档里一起改。
- 真实下载任务必须有文件证据，不能只用“页面打开了”作为完成。

### v0.5：真实小红书短链和 App-router 处理

处理过 `xhslink.com/o/...` 一类 App 路由短链。经验是：

- 纯 `curl -L` 不一定能拿到真实 note URL。
- 有些短链需要 App 或浏览器上下文。
- Downie 只能处理已经知道的真实 URL，不能凭空恢复 App-only URL。

当时的 fallback 思路是：

```text
普通 URL / SSR
-> 浏览器打开
-> Downie handoff
-> API / TikHub
-> Android App 路由恢复
```

### v0.8：主页批量抓取路线探索

做过一个作者主页批量抓取方向，路线对比包括：

```text
Chrome 扩展拦截网页接口 + 纯 curl
-> SSR __INITIAL_STATE__
-> Downie
-> TikHub
-> 第三方 XHS API
-> ADB 设备
```

经验：

- Chrome 扩展可以拦截 `/api/sns/web/v1/user_posted`、`/homefeed`、`/search/notes` 等接口，但稳定性和登录态绑定很强。
- SSR 里有时能看到 `window.__INITIAL_STATE__` 和 `user.notes`。
- TikHub/API 路线要先查 key，没有 key 就不要继续空跑。
- 网络和登录态失败要早停，不要让 AI 一直重复打开页面。

### v1.0：公开 GitHub 包

当前公开版本：

```text
GitHub: https://github.com/yuevthins/xhs-down-ai-cli
Release: v1.0.0
Commit: c9896e0
```

v1.0 做了这些：

- 把本机 `xhs-down` skill 打包成公开仓库。
- 加入 Codex / Claude Code / Gemini CLI / terminal 适配。
- 新增 `xhs_profile_covers.py`，用于只下载作者主页封面。
- 新增 `validate_manifest.py`，验证封面下载结果。
- 移除个人绝对路径，改用 `XHS_OUTPUT_DIR` / `XHS_DOWNLOAD_DIR`。
- 验证 tarball 快速安装能解出 `skills/xhs-down`。

v1.0 已验证案例：

```text
对象：@Pitch.不在办公室
输入：https://xhslink.com/m/5S6dZALRKgK
真实主页：Pitch.不在办公室 - 小红书
封面收集：109
封面下载：109
失败：0
manifest：collected=109, downloaded=109, failed=0
```

v1.0 的核心问题：

```text
能用，但不是好架构。
```

它是一次“把能力发布出去”的打包，不是一次真正的软件重构。

## 2. 参考过的项目、工具和机制

### 2.1 JoeanAmier/XHS-Downloader

参考点：

- 小红书图片 URL token 提取。
- 去水印图片 CDN 重建思路。
- 多 CDN fallback 思路。
- 视频流优先级：h265 / h264、按分辨率选择。

当前项目中的对应位置：

```text
references/xhs-patterns.md
scripts/xhs_download.py
```

注意：

当前项目没有完整复制该项目架构，只吸收了 URL / CDN / 媒体解析模式。

### 2.2 agent-browser

参考点：

- 用浏览器打开小红书主页。
- 复用登录态和真实页面渲染结果。
- 用 JS 从 DOM 中提取 `section.note-item`、`a.cover img`、`img[data-xhs-img]`。

已验证事实：

```text
同一个 xhslink.com/m 短链，curl -L 返回 404，但 agent-browser 能打开真实作者主页。
```

当前问题：

- 项目强耦合 agent-browser。
- 没有抽象 BrowserProvider。
- 没有 Playwright / static HTML fixture fallback。

### 2.3 Downie 4

参考点：

- macOS 上可以通过 Downie 快速处理某些已知真实 URL。
- `downie_handoff.py` 可以作为视频/page fallback。

边界：

- Downie 不能恢复 App-only 隐藏 URL。
- Downie 不是小红书元数据解析器。
- Downie 只应作为可选 fallback，不应成为核心依赖。

### 2.4 TikHub / 第三方 XHS API

参考点：

- 可以作为主页列表 API fallback。
- 适合在浏览器/SSR 路线不稳定时使用。

边界：

- 需要 `TIKHUB_API_KEY`。
- 没 key 时必须快速失败。
- 网络环境也可能失败，不能把 API 当成永远可用。

### 2.5 OpenAI / Codex Agent Skills

参考点：

- Skill 应该是 `SKILL.md` + 可选 scripts/references/assets。
- `description` 是触发的关键。
- Skill 要短，脚本用于确定性操作。

当前项目的问题：

- Skill 包里带了完整脚本，导致和根目录脚本重复。
- 更好的方式是让 skill 调用已安装的统一命令 `xhsdown`。

### 2.6 Claude Code Skills

参考点：

- Claude Code 也可以读取 `SKILL.md` 类 skill。
- 可复用同一个 Agent Skill 思路。

当前项目的问题：

- Claude 和 Codex 共用 `skills/xhs-down` 是合理的，但不应该因为这个复制业务脚本。

### 2.7 Gemini CLI Extensions

参考点：

- Gemini 不叫 skill，而是 extension。
- 需要 `gemini-extension.json`、`GEMINI.md`、`commands/*.toml`。

当前项目的问题：

- Gemini command 现在只是 prompt，让模型去运行脚本。
- 更好的方式是 prompt 里只暴露稳定命令：`xhsdown covers` / `xhsdown note` / `xhsdown author`。

## 3. 其他 AI 给过的关键建议

这些建议不一定都已落地，但应该作为 v2 重构输入。

### 3.1 Claude/其他 AI 对“跨 CLI skill 打包”的建议

核心建议：

```text
不要把下载能力绑定到某一个 AI CLI。
要做成“核心 CLI + 多适配器”。
```

具体建议：

- 核心能力放在可独立运行的脚本/包里。
- Codex / Claude / Gemini 只是薄适配层。
- Gemini 因为机制不同，应做 extension，而不是强行套 `SKILL.md`。
- public package 要去掉个人路径、cookie、浏览器 profile、下载结果。
- 安装命令要可复制，不要只写抽象说明。

已落地：

- 当前 v1.0 已有 `scripts/`、`skills/xhs-down`、`gemini-extension.json`、`commands/`。
- 已移除个人路径，输出目录改成 `XHS_OUTPUT_DIR` / `XHS_DOWNLOAD_DIR`。
- 已发布 GitHub release。

未彻底解决：

- “核心 CLI”还不是真正 package，只是多个脚本。
- adapter 仍有重复和脚本复制。

### 3.2 其他 AI 对“省事版”的隐含建议

用户明确反馈：

```text
现在的太重、太低效。
要让 ChatGPT 重构一个省事版本。
```

这意味着新版本不应追求更多功能，而应追求：

- 一个安装命令。
- 一个主命令。
- 一个统一输出协议。
- 一个验证命令。
- 一个轻量 skill。

## 4. 当前项目到底在做什么

当前项目提供 4 类能力：

1. 下载单篇小红书笔记
   - 目标：保存标题、正文、标签、图片、LivePhoto、视频、元数据。
   - 脚本：`scripts/xhs_download.py`

2. 批量下载作者主页笔记
   - 目标：打开作者主页，滚动收集所有笔记 URL，再调用单篇下载器批量下载。
   - 脚本：`scripts/xhs_author.py`

3. 只下载作者主页封面图
   - 目标：从主页卡片 DOM 里收集每篇笔记的封面图 CDN URL，下载封面文件，生成 `manifest.json`。
   - 脚本：`scripts/xhs_profile_covers.py`

4. 给不同 AI CLI 提供调用入口
   - Codex / Claude Code：`skills/xhs-down/SKILL.md`
   - Gemini CLI：`gemini-extension.json`、`GEMINI.md`、`commands/*.toml`
   - 普通终端：直接运行 `scripts/*.py`

当前不是一个“下载库 + 薄 CLI”的设计，而是一组脚本加几个 AI 适配层。

## 5. 当前文件结构

```text
xhs-down-ai-cli/
├── README.md
├── LICENSE
├── pyproject.toml
├── requirements.txt
├── GEMINI.md
├── gemini-extension.json
├── commands/
│   ├── xhs-covers.toml
│   └── xhs-down.toml
├── scripts/
│   ├── xhs_download.py
│   ├── xhs_author.py
│   ├── xhs_profile_covers.py
│   ├── validate_manifest.py
│   ├── downie_handoff.py
│   └── xhs_paths.py
├── skills/
│   └── xhs-down/
│       ├── SKILL.md
│       ├── agents/openai.yaml
│       ├── references/xhs-patterns.md
│       └── scripts/
│           ├── xhs_download.py
│           ├── xhs_author.py
│           ├── xhs_profile_covers.py
│           ├── validate_manifest.py
│           ├── downie_handoff.py
│           └── xhs_paths.py
├── adapters/
│   ├── codex/install.sh
│   ├── claude-code/install.sh
│   ├── gemini-cli/
│   └── generic-cli/PROMPT.md
└── tests/test_package.py
```

最重要的问题：`scripts/` 和 `skills/xhs-down/scripts/` 是两份重复脚本。这样做是为了让 `skills/xhs-down` 被单独安装时也能自带脚本，但维护上很糟糕。任何 bug fix 都要同步两份。

## 6. 当前运行逻辑

### 6.1 单篇笔记下载逻辑

入口：

```bash
python3 scripts/xhs_download.py "https://www.xiaohongshu.com/explore/<note_id>"
```

核心流程：

```text
输入 URL
-> normalize_url()
-> 如果是 xhslink.com 短链，尝试 requests HEAD/GET 跟随跳转
-> extract_note_id()
-> requests 获取 HTML
-> parse_initial_state()
-> 从 window.__INITIAL_STATE__ 里找 note.noteDetailMap[noteId].note
-> extract_note_data()
-> 下载 imageList / livePhoto / video
-> 写 note.md
-> 写 metadata.json
```

关键函数：

- `normalize_url`
- `resolve_short_url`
- `parse_initial_state`
- `extract_note_data`
- `pick_best_image_url`
- `select_best_video`
- `download_note`

单篇下载目前的优点：

- 不依赖浏览器。
- 能解析 SSR 里的 `__INITIAL_STATE__`。
- 能生成 Markdown 和 metadata。
- 能下载图片、视频、LivePhoto。

单篇下载目前的障碍：

- 如果短链是 App-router 形式，`curl/requests` 可能解析失败。
- 如果页面 HTML 不再暴露 `__INITIAL_STATE__`，就会失败。
- cookie 支持只是字符串或文件，没有统一 cookie manager。
- 报错和失败原因不够结构化。

### 6.2 作者主页批量下载逻辑

入口：

```bash
python3 scripts/xhs_author.py "https://xhslink.com/m/..." --list-only
python3 scripts/xhs_author.py "https://xhslink.com/m/..."
```

核心流程：

```text
输入主页 URL
-> agent-browser 打开页面
-> 注入 JS 滚动页面
-> 从 section.note-item a 中收集 noteId / href / xsec_token
-> 保存 author-notes.json
-> build_urls()
-> 批量调用 xhs_download.py
-> 合并 metadata.json
```

关键函数：

- `run_browser`
- `open_profile`
- `scroll_and_collect`
- `get_author_info`
- `build_urls`
- `batch_download`

作者下载目前的优点：

- 对小红书主页比纯 requests 更可靠。
- 已经验证过：短链 `curl -L` 可能返回 404，但浏览器能进入真实主页。
- 能从 DOM 中收集 profile card 的 note href。

作者下载目前的障碍：

- 强依赖 `agent-browser`，没有 fallback。
- `run_browser()` 拼接字符串并 `shell=True`，维护和安全都不好。
- JS 通过临时文件和 shell 重定向执行，跨平台不稳。
- 采集和下载耦合在一个脚本里。
- 批量下载是 subprocess 调用另一个 Python 脚本，不是函数调用。
- 收集失败时只能提示“页面可能没加载”，缺少诊断信息。

### 6.3 作者主页封面图下载逻辑

入口：

```bash
python3 scripts/xhs_profile_covers.py "https://xhslink.com/m/..."
```

核心流程：

```text
输入主页 URL
-> agent-browser 打开页面
-> 滚动页面
-> querySelectorAll('section.note-item')
-> 找 a.cover img / img[data-xhs-img]
-> 提取 coverUrl、noteId、title、href、cardIndex
-> requests 直接下载 xhscdn 图片
-> 写封面文件
-> 写 manifest.json
-> 写 README.md
```

已验证事实：

```text
案例：@Pitch.不在办公室
输入：https://xhslink.com/m/5S6dZALRKgK
浏览器解析到真实主页：Pitch.不在办公室 - 小红书
收集封面：109
下载封面：109
失败：0
输出目录：xhs-download/Pitch-not-in-office-covers-20260504
```

这个案例证明了：

- 主页封面抓取最好先走浏览器 DOM。
- `curl -L` 对这个短链返回 404，不可作为唯一发现方式。
- DOM 里的 `section.note-item` 和 `a.cover img` 可以拿到可下载的 `xhscdn` URL。

封面下载目前的优点：

- 目标清晰，速度较快。
- 输出 `manifest.json`，可验证。
- 不会下载每篇笔记所有内页，只下载主页封面。

封面下载目前的障碍：

- 仍然强依赖 `agent-browser`。
- 默认 session 名写死：`xhs-author`。
- JS 选择器是硬编码，页面结构变动就失败。
- 输出目录 slug 生成比较粗糙。
- 没有复用 `xhs_author.py` 的采集逻辑，两边重复写了浏览器滚动逻辑。

## 7. 当前 AI CLI 适配方案

### 7.1 Codex / Claude Code

当前使用 Agent Skills 形式：

```text
skills/xhs-down/SKILL.md
```

`SKILL.md` 负责：

- 告诉 AI 什么时候触发。
- 告诉 AI 应该运行哪个脚本。
- 要求 AI 汇报真实下载证据。
- 防止 AI 只给 checklist。

问题：

- `SKILL.md` 里包含一些运行策略，但没有能力自动保证脚本存在于全局 PATH。
- 由于 Skill 被单独安装时需要自带脚本，所以脚本被复制进 `skills/xhs-down/scripts/`，造成双份维护。

### 7.2 Gemini CLI

当前使用 Gemini Extension：

```text
gemini-extension.json
GEMINI.md
commands/xhs-covers.toml
commands/xhs-down.toml
```

问题：

- Gemini command 只是 prompt，不是真正的稳定 wrapper。
- command 中假设 `${extensionPath}/scripts/...` 可用，但现在 root extension 的 `commands/` 和 `scripts/` 可以配合，`adapters/gemini-cli/` 里又保留了一份说明，概念有点重复。

### 7.3 普通终端

直接运行：

```bash
python3 scripts/xhs_download.py ...
python3 scripts/xhs_author.py ...
python3 scripts/xhs_profile_covers.py ...
```

问题：

- 没有统一命令，例如 `xhs-down note`、`xhs-down author`、`xhs-down covers`。
- 没有 Python package console script。
- 用户必须记住多个脚本名。

## 8. 当前版本为什么“太重、太低效”

### 问题 1：核心代码重复

当前有两份脚本：

```text
scripts/*.py
skills/xhs-down/scripts/*.py
```

这是最大维护负担。修一个 bug 要同步两处。长远看必然漂移。

建议：

```text
只保留一份 Python package：src/xhs_down/
skills/xhs-down/scripts/ 里只放极薄 wrapper，或安装时引用 package 命令。
```

### 问题 2：入口太多，用户不知道该用哪个

当前有：

- `xhs_download.py`
- `xhs_author.py`
- `xhs_profile_covers.py`
- `downie_handoff.py`
- Gemini `/xhs-down`
- Gemini `/xhs-covers`
- Skill prompt

建议统一为一个 CLI：

```bash
xhsdown note <url>
xhsdown author <url>
xhsdown covers <url>
xhsdown validate <manifest>
xhsdown downie <url>
```

AI skill 只需要告诉模型：“运行 `xhsdown covers URL`，然后 `xhsdown validate manifest.json`。”

### 问题 3：浏览器自动化和业务逻辑耦合

当前业务脚本直接调用：

```text
agent-browser --session xhs-author --auto-connect ...
```

这样导致：

- agent-browser 不存在时直接失败。
- 浏览器没登录时失败。
- 页面没加载时失败。
- 无法切换 Playwright / CDP / 手工 HTML fixture。

建议抽象：

```text
BrowserProvider
├── AgentBrowserProvider
├── PlaywrightProvider（可选）
└── StaticHtmlProvider（测试用）
```

核心逻辑只接收 HTML / DOM 提取结果，不关心浏览器怎么打开。

### 问题 4：输出格式不统一

当前：

- 单篇下载写 `metadata.json`
- 作者批量写 `author-notes.json` 和合并后的 `metadata.json`
- 封面下载写 `manifest.json`
- 每个 note 是一个目录，封面是平铺文件

建议统一输出协议：

```text
run.json
items.jsonl
errors.jsonl
files/
```

或者保留现有用户友好的文件，但内部 manifest 统一：

```json
{
  "run_type": "note | author | covers",
  "input": "...",
  "resolved_url": "...",
  "items_total": 109,
  "items_success": 109,
  "items_failed": 0,
  "files": [...]
}
```

### 问题 5：测试覆盖太薄

当前测试只有：

- help 命令可运行
- 无私有路径泄漏
- manifest validator 能通过一个 mock manifest

这不覆盖：

- URL 正则解析
- XHS `__INITIAL_STATE__` 解析
- 图片 URL token 提取
- profile DOM cover 提取
- author note card 提取
- 失败重试
- cookie 文件读取
- 输出 manifest 完整性

建议新增 fixture-based tests：

```text
tests/fixtures/note_initial_state.html
tests/fixtures/profile_page.html
tests/fixtures/cover_manifest.json
```

用静态 HTML 验证解析逻辑，不依赖真实小红书网络。

### 问题 6：安装方式还是偏绕

当前 README 里有 tar 解包命令，也有 `$skill-installer`，也有 Gemini extension install。

更省事的方式：

```bash
pipx install git+https://github.com/yuevthins/xhs-down-ai-cli
xhsdown covers "https://xhslink.com/m/..."
```

AI skill 只作为说明层，不复制完整下载器。

### 问题 7：失败诊断不够明确

现在失败常见原因：

- 短链解析返回 404。
- 页面没登录。
- agent-browser 没连接到可用浏览器。
- DOM 选择器失效。
- XHS 页面没有 `__INITIAL_STATE__`。
- 图片 CDN 403 / 404 / 429。

建议输出结构化错误：

```json
{
  "code": "PROFILE_PAGE_NO_NOTES",
  "stage": "browser_collect",
  "message": "No section.note-item cards found",
  "suggestion": "Open the URL in a logged-in browser session and retry."
}
```

## 9. 推荐重构目标：省事版 v2

### 9.1 一句话目标

```text
把当前“多个脚本 + 多份 skill 适配”的包，重构成一个可 pipx 安装的 xhsdown CLI；AI skill 只负责触发和验收，不复制业务代码。
```

### 9.2 推荐目录结构

```text
xhs-down-ai-cli/
├── README.md
├── pyproject.toml
├── src/
│   └── xhs_down/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── models.py
│       ├── errors.py
│       ├── note.py
│       ├── profile.py
│       ├── covers.py
│       ├── browser/
│       │   ├── base.py
│       │   └── agent_browser.py
│       ├── output.py
│       └── validate.py
├── skills/
│   └── xhs-down/
│       ├── SKILL.md
│       └── agents/openai.yaml
├── adapters/
│   ├── claude-code/install.sh
│   ├── codex/install.sh
│   └── gemini-cli/
├── tests/
│   ├── fixtures/
│   │   ├── note_initial_state.html
│   │   └── profile_cards.html
│   ├── test_note_parse.py
│   ├── test_profile_parse.py
│   ├── test_covers.py
│   ├── test_output_manifest.py
│   └── test_cli.py
└── docs/
    └── CHATGPT_REBUILD_BRIEF.md
```

### 9.3 推荐统一 CLI

```bash
xhsdown note <url> [--output DIR] [--cookie-file FILE]
xhsdown author <url> [--output DIR] [--max N] [--list-only]
xhsdown covers <url> [--output DIR] [--max-rounds N]
xhsdown validate <manifest_or_run_json>
xhsdown doctor
```

`doctor` 应检查：

- Python 版本
- requests 可用
- agent-browser 是否存在
- `agent-browser --help` 是否可运行
- 输出目录是否可写
- 可选 Downie 是否存在

### 9.4 推荐统一输出

每次运行生成：

```text
<output>/
├── run.json
├── items.jsonl
├── errors.jsonl
├── files/
└── README.md
```

`run.json` 示例：

```json
{
  "schema_version": "xhsdown.run.v1",
  "run_type": "covers",
  "input": "https://xhslink.com/m/...",
  "resolved_url": "https://www.xiaohongshu.com/user/profile/...",
  "started_at": "2026-05-04T12:00:00",
  "finished_at": "2026-05-04T12:01:00",
  "items_total": 109,
  "items_success": 109,
  "items_failed": 0,
  "output_dir": "...",
  "browser_provider": "agent-browser",
  "used_cookies": false
}
```

### 9.5 推荐 AI skill 改法

`SKILL.md` 不要再携带 6 个 Python 脚本。只写：

```text
前置：确保 xhsdown 命令存在；如果不存在，提示安装。
下载封面：xhsdown covers <url>
下载单篇：xhsdown note <url>
批量作者：xhsdown author <url>
验收：xhsdown validate <run.json>
```

这样 skill 安装很轻，不用同步脚本。

可选地保留一个 `scripts/bootstrap.py`，自动检查和提示安装 `xhsdown`。

## 10. ChatGPT 重构任务书

下面这段可以直接复制给 ChatGPT：

```text
你要重构这个 GitHub 项目：https://github.com/yuevthins/xhs-down-ai-cli

目标：把当前过重的“小红书下载脚本 + AI skill 适配包”重构成一个更省事、更稳定、维护成本更低的 v2。

当前项目能运行，但问题很多：

1. 根目录 scripts/ 和 skills/xhs-down/scripts/ 有两份重复业务脚本，维护成本高。
2. 没有统一 CLI，用户要记住 xhs_download.py、xhs_author.py、xhs_profile_covers.py 等多个入口。
3. 作者主页和封面抓取强依赖 agent-browser 命令，浏览器自动化与业务逻辑耦合。
4. 输出协议不统一：metadata.json、author-notes.json、manifest.json 混用。
5. 测试覆盖太薄，只覆盖 help、路径泄漏和一个 manifest mock，没有覆盖解析逻辑。
6. Gemini / Codex / Claude 适配层有重复说明，skill 还携带完整脚本，不够轻。
7. 失败诊断不结构化，用户很难知道是短链 404、未登录、DOM 改版、CDN 失败还是浏览器 session 问题。

你需要设计并实现一个 v2，要求：

一、项目结构
- 使用 Python package 结构：src/xhs_down/
- 提供统一 CLI：xhsdown
- pyproject.toml 提供 console_scripts 或 project.scripts
- 保留 README、skills/xhs-down/SKILL.md、Gemini extension，但这些 AI 适配层只调用 xhsdown，不复制业务脚本。

二、CLI 命令
- xhsdown note <url>
- xhsdown author <url>
- xhsdown covers <url>
- xhsdown validate <run_json_or_manifest>
- xhsdown doctor

三、核心模块
- note.py：单篇笔记解析和下载
- profile.py：主页笔记卡片收集
- covers.py：主页封面收集和下载
- browser/base.py：浏览器 provider 协议
- browser/agent_browser.py：agent-browser 实现
- output.py：统一 run.json / items.jsonl / errors.jsonl 输出
- errors.py：结构化错误码
- config.py：输出目录、cookie、浏览器 session 配置

四、输出协议
每次运行写：
- run.json
- items.jsonl
- errors.jsonl
- files/
- README.md

run.json 必须包含：
- schema_version
- run_type
- input
- resolved_url
- started_at
- finished_at
- items_total
- items_success
- items_failed
- output_dir
- browser_provider
- used_cookies

五、浏览器抽象
不要让业务逻辑直接拼 agent-browser shell 字符串。
实现 BrowserProvider：
- open(url)
- wait_ready()
- eval_js(js)
- current_url()
- title()

先实现 AgentBrowserProvider。
以后可以加 PlaywrightProvider。

六、测试
新增 fixture 测试，不依赖真实小红书网络：
- note_initial_state.html：测试 __INITIAL_STATE__ 解析。
- profile_cards.html：测试 section.note-item / a.cover img 提取。
- manifest/run.json fixture：测试 validate。
- CLI smoke：测试 xhsdown --help、xhsdown doctor。

七、AI 适配层
Codex / Claude 的 SKILL.md 应该很薄：
- 触发条件
- 命令选择
- 验收规则
- 失败时报告结构

Gemini extension 只保留 commands：
- /xhs-covers -> xhsdown covers
- /xhs-down -> xhsdown note 或 xhsdown author

八、兼容迁移
保留旧脚本名作为 thin wrapper：
- scripts/xhs_download.py -> 调用 xhsdown note
- scripts/xhs_author.py -> 调用 xhsdown author
- scripts/xhs_profile_covers.py -> 调用 xhsdown covers

九、验收标准
- pipx install git+https://github.com/yuevthins/xhs-down-ai-cli 可用
- xhsdown --help 可用
- xhsdown doctor 可用
- python3 -m unittest discover -s tests 全过
- 没有 /Users/... 个人路径泄漏
- skill 包不再复制完整业务脚本
- README 中快速安装路径全部可执行
```

## 11. 省事版最小实现范围

如果不想一次重写太大，MVP 只做这些：

1. 新建 `src/xhs_down/cli.py`
2. 把三个脚本包装成统一命令：
   - `xhsdown note`
   - `xhsdown author`
   - `xhsdown covers`
3. `skills/xhs-down/scripts/` 先删掉重复大脚本，只保留一个 `bootstrap.py`
4. `SKILL.md` 改成调用 `xhsdown`
5. `validate_manifest.py` 升级成 `xhsdown validate`
6. README 改成：
   - `pipx install git+...`
   - `xhsdown covers URL`
7. 新增至少 3 个 fixture tests

这一步就能解决 70% 的“太重、太低效”。

## 12. 不建议继续堆的方向

不要继续做这些：

- 不要再为每个 AI CLI 复制一套脚本。
- 不要在 `SKILL.md` 里塞大量技术细节。
- 不要把浏览器会话、cookie、下载结果、个人路径写进仓库。
- 不要把真实小红书网络访问作为唯一测试。
- 不要让 `xhs_author.py` 通过 subprocess 调 `xhs_download.py`，应该函数级调用。
- 不要让失败只输出普通文本，必须结构化错误。

## 13. 当前版本仍然有价值的部分

重构时不要丢掉这些已经验证过的能力：

- `xhs_download.py` 对 `__INITIAL_STATE__` 的解析思路。
- 图片 CDN token 提取和候选 CDN fallback。
- 视频 h265/h264 选择逻辑。
- `xhs_profile_covers.py` 从主页 DOM 提取封面的思路。
- `manifest.json` 验收思想。
- `XHS_OUTPUT_DIR` / `XHS_DOWNLOAD_DIR` 环境变量。
- AI 最终回答必须报告真实文件和数量，不能只给 checklist。

## 14. 最终希望得到的新版本

理想的新版本应该让用户只记住两件事：

安装：

```bash
pipx install git+https://github.com/yuevthins/xhs-down-ai-cli
```

使用：

```bash
xhsdown covers "https://xhslink.com/m/..."
xhsdown note "https://www.xiaohongshu.com/explore/..."
xhsdown author "https://xhslink.com/m/..."
```

AI skill 的价值应该是：

```text
帮用户判断该运行哪个 xhsdown 命令，并严格验收文件是否真的落盘。
```

而不是：

```text
把一堆 Python 脚本复制进每个 AI CLI 的 skill 目录。
```
