"""Has a human touched this repo recently? Bot commits don't count."""
from __future__ import annotations

import datetime as dt
import os


def human_active(days: int, bot_name: str) -> bool:
    token, repo_name = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo_name:
        return True   # can't check (e.g. local run): never block
    try:
        from github import Auth, Github

        repo = Github(auth=Auth.Token(token)).get_repo(repo_name)
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
        created = repo.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=dt.timezone.utc)
        if created >= since:
            return True   # brand-new repos get a grace period
        for commit in repo.get_commits(since=since):
            author = commit.commit.author
            if author is None or author.name != bot_name:
                return True
        return False
    except Exception as exc:
        print(f"::warning::Activity check failed ({exc}); continuing.")
        return True
