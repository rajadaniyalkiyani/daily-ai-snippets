"""LLM access. Works with any OpenAI-compatible API (Groq by default)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "llama-3.3-70b-versatile"   # model names change: override with LLM_MODEL


class ParseError(Exception):
    pass


@dataclass
class Snippet:
    title: str
    summary: str
    code: str


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default   # treats empty strings as unset


def model_name() -> str:
    return _env("LLM_MODEL", DEFAULT_MODEL)


def generate(prompt: str) -> str:
    """Single LLM call. Network/auth/rate-limit errors propagate to the caller."""
    from openai import OpenAI   # imported lazily so tests don't need it

    api_key = os.environ.get("LLM_API_KEY")
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set (add it under Settings > Secrets > Actions).")
    client = OpenAI(api_key=api_key, base_url=_env("LLM_BASE_URL", DEFAULT_BASE_URL),
                    max_retries=4, timeout=60)   # SDK backs off automatically on 429/5xx
    response = client.chat.completions.create(
        model=model_name(),
        messages=[{"role": "user", "content": prompt}],
        max_tokens=int(_env("MAX_TOKENS", "4000")),
        temperature=0.4,
    )
    return response.choices[0].message.content or ""


def build_prompt(track, topic: str, recent: list[str],
                 previous_code: str | None = None, error: str | None = None) -> str:
    test_hint = {
        "python": "Put tests under `if __name__ == \"__main__\":` using `assert`.",
        "javascript": "Use `const assert = require(\"node:assert\");` and run the tests at the bottom of the file.",
    }.get(track.language, "Use assert-style tests.")
    covered = "\n".join(f"- {t}" for t in recent) or "- (nothing yet)"
    prompt = f"""You are writing one file for a public learning repository.

Language: {track.language}
Track: {track.name}
Topic for today: {topic}
Style notes: {track.style or "clear, beginner-friendly, well commented"}

Already covered in this track (do not repeat these):
{covered}

Write ONE complete, self-contained {track.language} source file with:
1. A top comment block containing: Problem, Approach, Time complexity, Space complexity.
2. A clean, readable solution. Standard library only; no network, no file I/O, no input().
3. Tests at the bottom that use assertions, cover edge cases, run when the file is executed
   directly, and print "All tests passed" on success. {test_hint}
   Rules for quality:
- Use the standard, well-known version of the problem. Do NOT invent extra constraints or tie-break rules.
- Write the simplest idiomatic solution, and return early where natural.
- Use plain functions with snake_case names, not a class, unless the topic needs one.
- If the problem says an answer is guaranteed, do not test impossible inputs.
- Write 4 to 6 focused tests: typical case, edge cases, duplicates or negatives where relevant.
- Keep the whole file under 70 lines, and keep comments short.
The file must finish running in under 5 seconds.

Reply in EXACTLY this format, with no markdown fences and nothing before or after:
===TITLE===
<short descriptive title, max 80 characters>
===SUMMARY===
<one or two sentences describing what the snippet teaches>
===CODE===
<the full source file>
"""
    if previous_code and error:
        prompt += f"""
Your previous attempt:
{previous_code}

It failed with:
{error}

Fix the problem and reply with the complete corrected file in the same format.
"""
    return prompt


_MARKER = re.compile(r"^===(TITLE|SUMMARY|CODE)===[ \t]*$", re.M)


def _strip_fences(code: str) -> str:
    lines = code.strip().splitlines()
    if lines and lines[0].lstrip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip("\n")


def parse_response(raw: str) -> Snippet:
    matches = list(_MARKER.finditer(raw))
    if not matches:
        raise ParseError("no ===TITLE=== / ===SUMMARY=== / ===CODE=== markers found")
    parts: dict[str, str] = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        parts[m.group(1)] = raw[m.end():end].strip()
    for key in ("TITLE", "CODE"):
        if not parts.get(key):
            raise ParseError(f"missing {key} section")
    code = _strip_fences(parts["CODE"])
    if not code:
        raise ParseError("CODE section is empty")
    return Snippet(title=" ".join(parts["TITLE"].split())[:80],
                   summary=" ".join(parts.get("SUMMARY", "").split()),
                   code=code)


def slugify(title: str, limit: int = 60) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:limit].strip("-")
    return slug or "snippet"
