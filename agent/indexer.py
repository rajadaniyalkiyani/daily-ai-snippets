"""Rebuilds the snippet index inside README.md (between the marker comments)."""
from __future__ import annotations

from pathlib import Path

START, END = "<!-- SNIPPET-INDEX:START -->", "<!-- SNIPPET-INDEX:END -->"


def _row(entry: dict) -> str:
    title = entry["title"].replace("|", "\\|")
    return f"| {entry['date']} | {entry['topic']} | [{title}]({entry['url']}) |"


def build_index(history: dict) -> str:
    tracks = history.get("tracks", {})
    if not any(t.get("done") for t in tracks.values()):
        return "_No snippets yet. The first one appears after the first successful run._"
    blocks = []
    for name in sorted(tracks):
        done = tracks[name].get("done", [])
        if not done:
            continue
        rows = "\n".join(_row(e) for e in sorted(done, key=lambda e: e["date"], reverse=True))
        blocks.append(f"### {name} ({len(done)} snippets)\n\n"
                      f"| Date | Topic | Snippet |\n|---|---|---|\n{rows}")
    return "\n\n".join(blocks)


def update_readme(readme: Path, history: dict) -> bool:
    text = Path(readme).read_text(encoding="utf-8")
    if START not in text or END not in text:
        print("::warning::README markers not found; index not updated.")
        return False
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    new = f"{head}{START}\n{build_index(history)}\n{END}{tail}"
    if new == text:
        return False
    Path(readme).write_text(new, encoding="utf-8")
    return True
