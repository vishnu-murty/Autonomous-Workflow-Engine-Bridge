# Autonomous Workflow Engine — Complete Implementation & Operations Guide

**Status:** Live & Verified End-to-End  
**Control Plane:** Raspberry Pi 4 Node 3 (`pi4-32-4gb-2` | `192.168.86.69` | `https://pi4-32-4gb-2.tail190cb3.ts.net`)  
**Automation & Sync Node:** Raspberry Pi 4 Node 1 (`pi4-256-8gb` | `192.168.86.79`)  
**AI Engine:** `OpenCode Assistant` (`opencode` v1.19.6) powered by **NVIDIA NIM** (`nvidia/nemotron-3.5-super-vl-120b-a12b`)  
**Approval Interface:** `HomeOpsBot` (`@homecluster_automationbot` on Telegram)  

---

## 1. End-to-End Architecture

![Autonomous AI Software Engineering Pipeline](awe_linkedin_pipeline.jpg)

1. **GitHub Issue Creation (`agent-ready`):**  
   A developer creates an issue in any repository under `vishnu-murty` and adds the `agent-ready` (or `go-ahead`) label.
2. **Automated GitHub → Multica Sync (`multica-github-sync.timer`):**  
   Every 5 minutes on Node 1, `/usr/local/bin/multica-github-sync.py`:
   - Discovers all active GitHub repositories and registers any new ones in Multica (`multica repo add`).
   - Maps each issue to its matching Multica project (auto-creating the project if needed).
   - Creates the Multica task in `todo` and auto-assigns **`OpenCode Assistant`**.
3. **Autonomous Execution on Node 3 (`OpenCode Assistant` + NVIDIA NIM):**  
   - Multica's Go backend dispatches `EventTaskWakeup` over WebSocket to the local `multica daemon`.
   - `OpenCode Assistant` clones the repo into an isolated scratch `workdir`, exports any referenced Google Drive specs via `rclone copy --drive-export-formats txt`, implements the changes, commits to a feature branch, pushes to GitHub, and opens a Pull Request with `Closes #<issue_number>`.
4. **1-Tap Telegram Approval (`HomeOpsBot`):**  
   - `telegram-pr-bot.service` on Node 1 detects the new PR within 30 seconds and sends a Telegram notification with **`✅ Approve & Merge`** and **`❌ Close PR`** buttons.
   - Tapping **`✅ Approve & Merge`** runs `gh pr merge --squash --delete-branch`, auto-closing the GitHub issue and immediately triggering `multica-github-sync.service` to mark the Multica ticket **`done`**.

---

## 2. Cluster Topology

![4-Node Raspberry Pi Homelab Cluster](awe_cluster_topology.jpg)

| Node | Hostname / IP | Role |
|---|---|---|
| **Node 1** | `pi4-256-8gb` (`192.168.86.79`) | Dokploy (`:3000`), Chrome Desktop (`:3001`), Kiosk Telemetry (`:3050`), `multica-github-sync.timer`, `telegram-pr-bot.service` (`HomeOpsBot`), `rclone-gdrive` |
| **Node 2** | `pi4-32-4gb-1` (`192.168.86.73`) | KuberAI (`:3051/:9100`) |
| **Node 3** | `pi4-32-4gb-2` (`192.168.86.69`) | Multica Web (`:3100`), Multica Backend (`:8085` + Tailscale Funnel), Postgres 17 (`pgvector`), `OpenCode Assistant` (NVIDIA NIM), `rclone-gdrive` |
| **Node 4** | `pi3-32-1gb` (`192.168.86.80`) | 5" Touchscreen Kiosk |

---

## 3. Key Implementation Details & Fixes Applied
- **Direct NVIDIA NIM Integration:** Bypassed OpenRouter's 50/day `:free` cap and third-party provider limits by configuring `nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b` directly in `~/.local/share/opencode/auth.json` and `~/.config/opencode/opencode.json` on both Node 1 and Node 3.
- **Systemd `HOME=/root` Parity:** Added `Environment="HOME=/root"` to both `multica-github-sync.service` and `telegram-pr-bot.service` so `gh` CLI and `multica` CLI locate their credentials in background services.
- **Google Drive FUSE Safety:** Configured `OpenCode Assistant` instructions to export Google Docs via `rclone copy --drive-export-formats txt` rather than scanning `/mnt`.
