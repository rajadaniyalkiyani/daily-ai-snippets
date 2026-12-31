"""Loads and validates curriculum.yaml. Errors are collected and reported together."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from agent.validator import SUPPORTED


class ConfigError(Exception):
    pass


NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
PATH_RE = re.compile(r"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


@dataclass
class Settings:
    window_start_hour: int = 6
    window_end_hour: int = 22
    inactivity_days: int = 30
    max_attempts: int = 3


@dataclass
class Track:
    name: str
    language: str
    folder: str
    start: dt.date
    end: dt.date
    topics: list[str]
    style: str = ""
    target_repo: str | None = None
    target_branch: str = "main"


@dataclass
class Curriculum:
    settings: Settings = field(default_factory=Settings)
    tracks: list[Track] = field(default_factory=list)


def _to_date(value) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def _parse_settings(raw: dict, errors: list[str]) -> Settings:
    s = Settings()
    for key in ("window_start_hour", "window_end_hour", "inactivity_days", "max_attempts"):
        if key in raw:
            if isinstance(raw[key], int) and not isinstance(raw[key], bool):
                setattr(s, key, raw[key])
            else:
                errors.append(f"settings.{key} must be an integer")
    if not (0 <= s.window_start_hour < s.window_end_hour <= 24):
        errors.append("settings: need 0 <= window_start_hour < window_end_hour <= 24")
    if s.inactivity_days < 0:
        errors.append("settings.inactivity_days must be >= 0 (0 disables the pause)")
    if not (1 <= s.max_attempts <= 5):
        errors.append("settings.max_attempts must be between 1 and 5")
    return s


def _parse_track(raw, index: int, errors: list[str]) -> Track | None:
    where = f"tracks[{index}]"
    if not isinstance(raw, dict):
        errors.append(f"{where} must be a mapping")
        return None
    name = raw.get("name")
    where = f"track '{name}'" if isinstance(name, str) else where
    problems = []

    if not (isinstance(name, str) and NAME_RE.match(name)):
        problems.append("name must be lowercase letters, digits and dashes")
    language = raw.get("language")
    if language not in SUPPORTED:
        problems.append(f"language must be one of {sorted(SUPPORTED)}")
    folder = raw.get("folder")
    if not (isinstance(folder, str) and PATH_RE.match(folder)
            and not any(seg in (".", "..") for seg in folder.split("/"))):
        problems.append("folder must be a simple relative path like 'dsa-python'")
    start, end = _to_date(raw.get("start")), _to_date(raw.get("end"))
    if start is None or end is None:
        problems.append("start and end must be dates like 2026-12-07")
    elif start > end:
        problems.append("start must not be after end")
    topics = raw.get("topics")
    if not (isinstance(topics, list) and topics
            and all(isinstance(t, str) and t.strip() for t in topics)):
        problems.append("topics must be a non-empty list of strings")
    elif len(set(topics)) != len(topics):
        problems.append("topics must not contain duplicates")
    target_repo = raw.get("target_repo")
    if target_repo is not None and not (isinstance(target_repo, str) and REPO_RE.match(target_repo)):
        problems.append("target_repo must look like 'owner/repo'")
    branch = raw.get("target_branch", "main")
    if not (isinstance(branch, str) and branch.strip()):
        problems.append("target_branch must be a non-empty string")

    if problems:
        errors.extend(f"{where}: {p}" for p in problems)
        return None
    return Track(name=name, language=language, folder=folder, start=start, end=end,
                 topics=[t.strip() for t in topics], style=str(raw.get("style", "")),
                 target_repo=target_repo, target_branch=branch)


def load_config(path: Path) -> Curriculum:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"{path} not found")
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML syntax error: {exc}")
    if not isinstance(raw, dict):
        raise ConfigError("curriculum.yaml must contain a mapping with a 'tracks' list")

    errors: list[str] = []
    settings = _parse_settings(raw.get("settings") or {}, errors)
    raw_tracks = raw.get("tracks")
    tracks: list[Track] = []
    if not isinstance(raw_tracks, list) or not raw_tracks:
        errors.append("'tracks' must be a non-empty list")
    else:
        for i, item in enumerate(raw_tracks):
            track = _parse_track(item, i, errors)
            if track:
                tracks.append(track)
        names = [t.name for t in tracks]
        for dup in {n for n in names if names.count(n) > 1}:
            errors.append(f"duplicate track name '{dup}'")
    if errors:
        raise ConfigError("\n".join(f"- {e}" for e in errors))
    return Curriculum(settings=settings, tracks=tracks)
