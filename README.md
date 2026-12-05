# Autonomous Workflow Engine Bridge

Automated **GitHub ↔ Multica ↔ OpenCode (NVIDIA NIM) ↔ Telegram** bridge for self-hosted AI software engineering on a Raspberry Pi cluster.

![Autonomous AI Software Engineering Pipeline](docs/images/awe_linkedin_pipeline.jpg)

## Features
- **1-Minute GitHub Sync (`scripts/multica-github-sync.py`):**
  - Auto-discovers all active GitHub repos and registers them in Multica.
  - Auto-creates/maps Multica projects per repository.
  - Triggers `OpenCode Assistant` automatically when an issue is labeled `agent-ready` or `go-ahead`.
  - Auto-marks both GitHub-linked tickets and `[AI Review]` tickets as `done` once PRs are merged.
- **2-Agent AI Code Review & Telegram Gate (`scripts/telegram-pr-bot.py`):**
  - Auto-dispatches `OpenCode Reviewer` to inspect diffs and squash-merge clean PRs.
  - Supports a per-ticket `human-review` label to pause and send **1-tap `✅ Approve & Merge` / `❌ Close PR`** buttons in Telegram.

## Quick Setup
1. Install `gh` CLI (`gh auth login`), `multica` CLI (`multica login`), and `opencode` (`nvidia` / `openrouter` auth).
2. Copy `scripts/*.py` to `/usr/local/bin/` and `chmod +x`.
3. Set `TELEGRAM_BOT_TOKEN` in `systemd/telegram-pr-bot.service` and copy `systemd/*` to `/etc/systemd/system/`.
4. Enable & start:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now multica-github-sync.timer telegram-pr-bot.service
   ```

See [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md) for the full architecture and cluster topology.
