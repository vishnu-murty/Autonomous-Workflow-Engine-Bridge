#!/usr/bin/env python3
"""Telegram PR Approval & Multica Status Bot for Raspberry Pi Cluster."""
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request

BOT_TOKEN = "os.environ.get("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN")"
API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
STATE_FILE = "/root/.multica/telegram_pr_bot_state.json"
GITHUB_OWNER = "vishnu-murty"


def tg_call(method, payload=None):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        f"{API_URL}/{method}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=35) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"chat_id": None, "offset": 0, "notified_prs": []}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def run_cmd(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def get_open_prs():
    rc, out, _ = run_cmd([
        "gh", "repo", "list", GITHUB_OWNER, "--limit", "100", "--json", "nameWithOwner,isArchived"
    ])
    if rc != 0 or not out:
        return []
    repos = [r["nameWithOwner"] for r in json.loads(out) if not r.get("isArchived")]
    prs = []
    for repo in repos:
        rc2, out2, _ = run_cmd([
            "gh", "pr", "list", "--repo", repo, "--state", "open",
            "--json", "number,title,url,headRefName"
        ])
        if rc2 == 0 and out2:
            for pr in json.loads(out2):
                pr["repo"] = repo
                prs.append(pr)
    return prs



import re

def requires_human_review(repo, pr_num):
    rc, out, _ = run_cmd(["gh", "pr", "view", str(pr_num), "--repo", repo, "--json", "body,labels"])
    if rc != 0 or not out:
        return False
    data = json.loads(out)
    pr_labels = [lb.get("name", "").lower() for lb in data.get("labels", [])]
    if "human-review" in pr_labels:
        return True
    body = data.get("body") or ""
    for m in re.findall(r"(?:closes|fixes|resolves)\s+#(\d+)", body, re.I):
        rc2, out2, _ = run_cmd(["gh", "issue", "view", m, "--repo", repo, "--json", "labels"])
        if rc2 == 0 and out2:
            ilabels = [lb.get("name", "").lower() for lb in json.loads(out2).get("labels", [])]
            if "human-review" in ilabels:
                return True
    return False

def send_pr_alert(chat_id, pr):
    key = f"{pr['repo']}#{pr['number']}"
    text = (
        f"🚀 *New Pull Request Ready for Review*\n\n"
        f"*Repo:* `{pr['repo']}`\n"
        f"*PR #{pr['number']}:* {pr['title']}\n"
        f"*Branch:* `{pr['headRefName']}`\n"
        f"*Link:* {pr['url']}"
    )
    kb = {
        "inline_keyboard": [[
            {"text": "✅ Approve & Merge", "callback_data": f"merge|{key}"},
            {"text": "❌ Close PR", "callback_data": f"close|{key}"},
        ]]
    }
    tg_call("sendMessage", {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
        "reply_markup": kb,
    })


def handle_updates(state):
    res = tg_call("getUpdates", {"offset": state["offset"], "timeout": 10})
    for upd in res.get("result", []):
        state["offset"] = upd["update_id"] + 1
        if "message" in upd:
            msg = upd["message"]
            chat_id = msg["chat"]["id"]
            if not state.get("chat_id"):
                state["chat_id"] = chat_id
            txt = (msg.get("text") or "").strip()
            if txt.startswith("/start"):
                tg_call("sendMessage", {
                    "chat_id": chat_id,
                    "text": "✅ *HomeOpsBot connected!*\nYou'll get instant PR alerts with 1-tap Merge buttons.\nCommands: `/status`",
                    "parse_mode": "Markdown",
                })
            elif txt.startswith("/status"):
                prs = get_open_prs()
                _, issues_out, _ = run_cmd(["multica", "issue", "list", "--output", "json"])
                active = []
                if issues_out:
                    parsed = json.loads(issues_out)
                    items = parsed.get("issues", []) if isinstance(parsed, dict) else parsed
                    for iss in items:
                        if iss.get("status") in ("todo", "in_progress", "in_review"):
                            active.append(f"• `{iss['identifier']}` [{iss['status']}]: {iss['title'][:50]}")
                pr_lines = [f"• `{p['repo']}#{p['number']}`: {p['title'][:50]}" for p in prs]
                reply = (
                    f"📊 *Cluster & Multica Status*\n\n"
                    f"*Open PRs ({len(prs)}):*\n" + ("\n".join(pr_lines) if pr_lines else "None") + "\n\n"
                    f"*Active Multica Tasks ({len(active)}):*\n" + ("\n".join(active[:10]) if active else "None")
                )
                tg_call("sendMessage", {"chat_id": chat_id, "text": reply, "parse_mode": "Markdown"})
        elif "callback_query" in upd:
            cq = upd["callback_query"]
            cq_id = cq["id"]
            chat_id = cq["message"]["chat"]["id"]
            data = cq.get("data", "")
            if "|" in data:
                action, key = data.split("|", 1)
                repo, num = key.split("#", 1)
                if action == "merge":
                    rc, out, err = run_cmd([
                        "gh", "pr", "merge", num, "--repo", repo, "--squash", "--delete-branch"
                    ])
                    if rc == 0:
                        subprocess.Popen(["systemctl", "start", "multica-github-sync.service"])
                    msg = f"✅ Merged `{key}`!" if rc == 0 else f"⚠️ Merge failed for `{key}`:\n{err}"
                    tg_call("answerCallbackQuery", {"callback_query_id": cq_id, "text": "Done!" if rc == 0 else "Failed"})
                    tg_call("sendMessage", {"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"})
                elif action == "close":
                    rc, out, err = run_cmd(["gh", "pr", "close", num, "--repo", repo])
                    msg = f"❌ Closed `{key}`." if rc == 0 else f"⚠️ Close failed:\n{err}"
                    tg_call("answerCallbackQuery", {"callback_query_id": cq_id, "text": "Closed"})
                    tg_call("sendMessage", {"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"})


def main():
    state = load_state()
    last_pr_check = 0
    while True:
        try:
            handle_updates(state)
            now = time.time()
            if state.get("chat_id") and now - last_pr_check >= 30:
                last_pr_check = now
                for pr in get_open_prs():
                    key = f"{pr['repo']}#{pr['number']}"
                    if key not in state["notified_prs"]:
                        if requires_human_review(pr["repo"], pr["number"]):
                            send_pr_alert(state["chat_id"], pr)
                        else:
                            run_cmd([
                                "multica", "issue", "create",
                                "--title", f"[AI Review] {key}: {pr['title'][:60]}",
                                "--description", f"Review PR #{pr['number']} in {pr['repo']} ({pr['url']}). Check diff, approve, and merge if clean.",
                                "--status", "todo",
                                "--assignee", "OpenCode Reviewer",
                            ])
                            tg_call("sendMessage", {
                                "chat_id": state["chat_id"],
                                "text": f"🤖 *OpenCode Reviewer* dispatched for `{key}`\n{pr['url']}",
                                "parse_mode": "Markdown",
                            })
                        state["notified_prs"].append(key)
            save_state(state)
        except Exception as e:
            print(f"Error: {e}", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
