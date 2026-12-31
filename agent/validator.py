"""Per-language validation: syntax check, then actually run the snippet's own tests.

Generated code is executed, so it runs in a temp directory with a scrubbed
environment (no API keys or tokens) and a hard timeout. It is NOT a full sandbox:
network access is not blocked. Keep that in mind before adding new languages.
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import tempfile

SUPPORTED = {
    "python": {"ext": ".py", "comment": "#"},
    "javascript": {"ext": ".js", "comment": "//"},
}

TIMEOUT_SECONDS = 10


def _clean_env(home: str) -> dict:
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": home,
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _run(cmd: list[str], cwd: str) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, env=_clean_env(cwd), capture_output=True,
            text=True, timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return False, f"Timed out after {TIMEOUT_SECONDS}s (infinite loop or too slow)."
    except FileNotFoundError as exc:
        return False, f"Required tool not found: {exc}"
    output = ((proc.stdout or "") + (proc.stderr or "")).strip()
    return proc.returncode == 0, output[-800:]


def _check_python(code: str, workdir: str) -> tuple[bool, str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"SyntaxError: {exc}"
    if not any(isinstance(node, ast.Assert) for node in ast.walk(tree)):
        return False, "No `assert` statements found: the file must contain tests."
    path = os.path.join(workdir, "snippet.py")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(code)
    return _run([sys.executable, "-I", path], workdir)


def _check_javascript(code: str, workdir: str) -> tuple[bool, str]:
    if "assert" not in code:
        return False, "No assertions found: the file must contain tests."
    node = shutil.which("node")
    if not node:
        return False, "Node.js is not installed on this machine."
    path = os.path.join(workdir, "snippet.js")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(code)
    ok, out = _run([node, "--check", path], workdir)
    if not ok:
        return False, f"Syntax error: {out}"
    return _run([node, path], workdir)


_CHECKERS = {"python": _check_python, "javascript": _check_javascript}

MAX_LINES = 120


def validate(language: str, code: str) -> tuple[bool, str]:
    """Return (ok, message). On failure the message is fed back to the LLM."""
    # if len(code.splitlines()) > MAX_LINES:
    #     return False, f"File is too long (over {MAX_LINES} lines). Simplify it."
    checker = _CHECKERS.get(language)
    if checker is None:
        return False, f"Unsupported language: {language}"
    with tempfile.TemporaryDirectory() as workdir:
        return checker(code, workdir)
