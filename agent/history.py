"""Progress tracking stored in data/history.json (committed with each run)."""
from __future__ import annotations

import json
from pathlib import Path

MAX_TOPIC_FAILURES = 2   # after this many failed runs a topic is skipped


def load(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}
    data.setdefault("last_run_date", None)
    data.setdefault("tracks", {})
    return data


def save(path: Path, history: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


def _track(history: dict, name: str) -> dict:
    t = history["tracks"].setdefault(name, {"done": [], "failures": {}})
    t.setdefault("done", [])
    t.setdefault("failures", {})
    return t


def next_topic(track, history: dict) -> str | None:
    t = _track(history, track.name)
    done = {e["topic"] for e in t["done"]}
    for topic in track.topics:
        if topic in done:
            continue
        if t["failures"].get(topic, 0) >= MAX_TOPIC_FAILURES:
            continue
        return topic
    return None


def recent_titles(history: dict, name: str, limit: int = 10) -> list[str]:
    return [e["title"] for e in _track(history, name)["done"][-limit:]]


def record_success(history: dict, name: str, entry: dict, day: str) -> None:
    _track(history, name)["done"].append(entry)
    history["last_run_date"] = day


def record_failure(history: dict, name: str, topic: str) -> None:
    f = _track(history, name)["failures"]
    f[topic] = f.get(topic, 0) + 1
