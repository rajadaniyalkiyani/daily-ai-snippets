"""Pushes a file to ANOTHER repo through the GitHub API (needs MY_GITHUB_TOKEN)."""
from __future__ import annotations

import os


class PublishError(Exception):
    pass


def _client():
    token = os.environ.get("MY_GITHUB_TOKEN")
    if not token:
        raise PublishError("MY_GITHUB_TOKEN secret is required when a track sets target_repo.")
    from github import Auth, Github
    return Github(auth=Auth.Token(token))


def _explain(exc, repo: str) -> PublishError:
    status = getattr(exc, "status", None)
    hints = {
        401: "the token is invalid or expired",
        403: "the token lacks 'Contents: Read and write' on this repo",
        404: "the repo or branch does not exist, or the token cannot see it",
    }
    return PublishError(f"GitHub API error {status} for {repo}: "
                        f"{hints.get(status, 'unexpected error')}.")


def check_target(repo_name: str, branch: str) -> None:
    """Run BEFORE calling the LLM so a bad target doesn't waste a generation."""
    from github import GithubException
    gh = _client()
    try:
        repo = gh.get_repo(repo_name)
        repo.get_branch(branch)
    except GithubException as exc:
        raise _explain(exc, repo_name)
    perms = getattr(repo, "permissions", None)
    if perms is not None and not perms.push:
        raise PublishError(f"The token has no write access to {repo_name}.")


def publish(repo_name: str, branch: str, path: str, content: str, message: str,
            bot_name: str, bot_email: str) -> str:
    """Create the file. Returns 'created' or 'exists' (existing files are never overwritten)."""
    from github import GithubException, InputGitAuthor
    repo = _client().get_repo(repo_name)
    try:
        repo.get_contents(path, ref=branch)
        return "exists"
    except GithubException as exc:
        if exc.status != 404:
            raise _explain(exc, repo_name)
    try:
        who = InputGitAuthor(bot_name, bot_email)
        repo.create_file(path, message, content, branch=branch, author=who, committer=who)
    except GithubException as exc:
        raise _explain(exc, repo_name)
    return "created"
