#!/usr/bin/env python3
"""Sync all GitHub repos and open issues for vishnu-murty into Multica."""
import json
import os
import subprocess

STATE_FILE = "/root/.multica/github_sync_state.json"
GITHUB_OWNER = "vishnu-murty"


def run_json(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    out = res.stdout.strip()
    return json.loads(out) if out else []


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"issues": {}}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def sync_repos():
    gh_repos = run_json([
        "gh", "repo", "list", GITHUB_OWNER,
        "--limit", "200",
        "--json", "nameWithOwner,url,isArchived"
    ])
    existing = run_json(["multica", "repo", "list", "--output", "json"])
    existing_urls = {r.get("url", "").rstrip(".git").lower() for r in existing}

    added = []
    active_repos = []
    for r in gh_repos:
        if r.get("isArchived"):
            continue
        name = r["nameWithOwner"]
        active_repos.append(name)
        clone_url = f"https://github.com/{name}.git"
        norm = clone_url.rstrip(".git").lower()
        if norm not in existing_urls:
            subprocess.run(["multica", "repo", "add", clone_url], check=True, capture_output=True)
            added.append(name)
    return active_repos, added



def get_project_map():
    projs = run_json(["multica", "project", "list", "--output", "json"])
    return {pr.get("title", "").lower(): pr["id"] for pr in projs if pr.get("title")}

def sync_issues(active_repos, state):
    proj_map = get_project_map()
    synced_issues = state.setdefault("issues", {})
    created = []
    for repo in active_repos:
        try:
            issues = run_json([
                "gh", "issue", "list", "--repo", repo,
                "--state", "open", "--limit", "100",
                "--json", "number,title,body,url,labels"
            ])
        except subprocess.CalledProcessError:
            continue

        for iss in issues:
            key = f"{repo}#{iss['number']}"
            labels = [lb.get("name", "").lower() for lb in iss.get("labels", [])]
            is_ready = any(x in labels for x in ("agent-ready", "go-ahead"))
            if key in synced_issues:
                if is_ready and not state.get("triggered", {}).get(key):
                    picl_id = synced_issues[key]
                    subprocess.run(["multica", "issue", "status", picl_id, "todo"], check=True, capture_output=True)
                    subprocess.run(["multica", "issue", "assign", picl_id, "--to", "OpenCode Assistant"], check=True, capture_output=True)
                    state.setdefault("triggered", {})[key] = True
                continue
            status = "todo" if is_ready else "backlog"
            short_repo = repo.split("/")[-1]
            title = f"[{short_repo}#{iss['number']}] {iss['title']}"
            body = f"GitHub Issue: {iss['url']}\nRepository: {repo}\n\n{iss.get('body') or ''}"
            proj_id = proj_map.get(short_repo.lower())
            if not proj_id:
                new_pr = run_json(["multica", "project", "create", "--title", short_repo, "--output", "json"])
                proj_id = new_pr.get("id")
                if proj_id:
                    proj_map[short_repo.lower()] = proj_id
            cmd = [
                "multica", "issue", "create",
                "--title", title,
                "--description", body,
                "--status", status,
                "--output", "json"
            ]
            if proj_id:
                cmd.extend(["--project", proj_id])
            if status == "todo":
                cmd.extend(["--assignee", "OpenCode Assistant"])
            res = run_json(cmd)
            synced_issues[key] = res.get("identifier") or res.get("id")
            created.append((key, synced_issues[key], status))
    return created



def sync_closed_issues(state):
    synced_issues = state.get("issues", {})
    closed_count = 0
    for key, picl_id in list(synced_issues.items()):
        if not picl_id or state.get("closed", {}).get(key):
            continue
        repo, num = key.split("#", 1)
        try:
            res = run_json(["gh", "issue", "view", num, "--repo", repo, "--json", "state"])
            if res.get("state") == "CLOSED":
                subprocess.run(["multica", "issue", "status", picl_id, "done"], check=True, capture_output=True)
                state.setdefault("closed", {})[key] = True
                closed_count += 1
        except subprocess.CalledProcessError:
            continue
    return closed_count


def sync_closed_ai_reviews():
    import re
    parsed = run_json(["multica", "issue", "list", "--output", "json"])
    items = parsed.get("issues", []) if isinstance(parsed, dict) else parsed
    for iss in items:
        if iss.get("status") != "in_review":
            continue
        title = iss.get("title", "")
        m = re.match(r"^\[AI Review\]\s+([^#\s]+)#(\d+):", title)
        if not m:
            continue
        repo, pr_num = m.group(1), m.group(2)
        try:
            pr = run_json(["gh", "pr", "view", pr_num, "--repo", repo, "--json", "state"])
            if pr.get("state") in ("MERGED", "CLOSED"):
                subprocess.run(["multica", "issue", "status", iss["identifier"], "done"], check=True, capture_output=True)
        except subprocess.CalledProcessError:
            continue

def main():
    state = load_state()
    active_repos, added_repos = sync_repos()
    created_issues = sync_issues(active_repos, state)
    closed_issues = sync_closed_issues(state)
    sync_closed_ai_reviews()
    save_state(state)
    print(f"Active GitHub repos: {len(active_repos)} | Newly added to Multica: {len(added_repos)} {added_repos}")
    print(f"Newly synced GitHub issues: {len(created_issues)} {created_issues}")
    print(f"Auto-marked done from closed GitHub issues: {closed_issues}")


if __name__ == "__main__":
    main()
