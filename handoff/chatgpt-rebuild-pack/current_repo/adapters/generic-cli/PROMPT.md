# Generic AI CLI Prompt

Use this repository as a deterministic tool surface for Xiaohongshu downloads.

When the user asks to download XHS content:

1. Determine target type: single note, author profile, cover-only profile scrape, or video handoff.
2. Run the matching script from `scripts/`.
3. Verify output files, metadata, and manifest counts.
4. Report command, output directory, counts, and any blockers.

Never answer with only a checklist when a real URL was provided.
