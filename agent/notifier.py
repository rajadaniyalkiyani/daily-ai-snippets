"""Opens a GitHub Issue (once) so the owner knows why the agent paused or stopped."""
from __future__ import annotations

import os


def open_issue_once(title: str, body: str) -> None:
    print(f"::notice::{title}")
    token, repo_name = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo_name:
        print(f"[local run] {title}\n{body}")
        return
    try:
        from github import Auth, Github

        repo = Github(auth=Auth.Token(token)).get_repo(repo_name)
        for issue in repo.get_issues(state="open"):
            if issue.title == title:
                return   # already reported, don't spam
        repo.create_issue(title=title, body=body)
    except Exception as exc:   # notification must never crash the run
        print(f"::warning::Could not open issue '{title}': {exc}")
