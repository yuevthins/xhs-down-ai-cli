# ChatGPT 重构输入包

这个文件包用于把 `xhs-down-ai-cli` 交给 ChatGPT 或其他 AI 重构成一个更省事、更轻、更稳定的版本。

## 先读顺序

1. `docs/CHATGPT_REBUILD_BRIEF.md`
   - 主说明书。
   - 已经写清楚项目背景、版本历史、参考项目、其他 AI 建议、当前框架、运行逻辑、痛点、重构目标和 ChatGPT 任务书。

2. `MANIFEST.md`
   - 本文件包包含什么、每类文件有什么用途。

3. `current_repo/`
   - 当前 v1.0 项目快照。
   - ChatGPT 重构时应该以这里的代码和文档为输入，不需要再去猜当前项目结构。

## 当前判断

当前版本可以跑通，但不是理想长期架构。核心问题不是功能缺失，而是：

- 入口太多。
- 脚本重复。
- Skill 和业务逻辑耦合过重。
- 输出结构不统一。
- 对 `agent-browser` 依赖太硬。
- 给不同 AI CLI 的适配层太厚。

重构目标是把它收敛成一个统一 CLI：

```bash
xhsdown note <url>
xhsdown author <url>
xhsdown covers <url>
xhsdown validate <run-dir>
xhsdown doctor
```

Codex / Claude Code / Gemini CLI 只应该作为薄包装层调用这个 CLI，不应该各自复制业务逻辑。

## 给 ChatGPT 的一句话任务

请基于 `docs/CHATGPT_REBUILD_BRIEF.md` 和 `current_repo/`，把当前项目重构成省事版 v2：统一 Python 包、统一 CLI、统一输出格式、可测试的浏览器抽象、轻量 AI 适配层，并保留当前 v1.0 已验证过的下载能力。

