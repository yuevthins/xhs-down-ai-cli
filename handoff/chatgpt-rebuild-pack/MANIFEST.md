# 文件包清单

## 顶层文件

- `README.md`
  - 给 ChatGPT / 其他 AI 的入口说明。

- `MANIFEST.md`
  - 本清单。

## docs/

- `CHATGPT_REBUILD_BRIEF.md`
  - 最重要的重构说明书。
  - 包含：
    - 项目上下文和目标
    - 当前框架与运行逻辑
    - 参考过的项目和机制
    - 其他 AI 给过的建议
    - 重要版本历史
    - 当前运行障碍
    - 省事版 v2 目标架构
    - ChatGPT 可直接执行的重构任务书

## current_repo/

这是当前仓库快照，用于让 ChatGPT 看到真实项目，而不是只看说明文字。

### 核心项目文件

- `README.md`
- `LICENSE`
- `pyproject.toml`
- `requirements.txt`

### CLI / 脚本层

- `scripts/`
  - 当前顶层 Python 脚本。
  - 也是 v2 应该收敛进 `src/xhs_down/` 的主要逻辑来源。

- `commands/`
  - Gemini CLI command 配置。

### Skill 层

- `skills/xhs-down/`
  - Codex / Claude Code 可读的 Skill 结构。
  - 当前版本的问题是 scripts 在这里也复制了一份，v2 应该改成只调用统一 CLI。

### AI 适配层

- `adapters/codex/`
  - Codex 安装脚本。

- `adapters/claude-code/`
  - Claude Code 安装脚本。

- `adapters/gemini-cli/`
  - Gemini CLI extension 配置和 command 文件。

### 测试

- `tests/`
  - 当前测试较薄，只能证明包结构和部分脚本存在。
  - v2 应该补充 CLI 参数、输出目录、失败模式、provider mock 的测试。

### 旧文档和配置

- `docs/`
  - 包含原始重构说明。

- `GEMINI.md`
- `gemini-extension.json`
  - Gemini CLI 顶层适配文件。

## 重构时不要忽略的事实

- `v1.0.0` 已经发布到 GitHub。
- 当前 repo 地址：`https://github.com/yuevthins/xhs-down-ai-cli`
- 当前版本已经证明过真实案例能力：抓取过 `@Pitch.不在办公室` 的 109 张封面。
- 但当前架构仍然偏重，适合验证，不适合作为长期省事工具。

