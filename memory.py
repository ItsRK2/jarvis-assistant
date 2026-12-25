# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Saved memory: facts about the user, answer style, and saved routines.

Stored in memory.json next to the app. Safe to delete; it is recreated empty.
"""
import json
import threading
from pathlib import Path

import config

FILE = config.BASE_DIR / "memory.json"
_LOCK = threading.Lock()
DEFAULT = {"facts": [], "style": None, "routines": {}}
MAX_FACTS = 20
MAX_FACT_CHARS = 200


def _load() -> dict:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            out = dict(DEFAULT)
            out.update(data)
            if not isinstance(out.get("facts"), list):
                out["facts"] = []
            if not isinstance(out.get("routines"), dict):
                out["routines"] = {}
            return out
    except (OSError, ValueError):
        pass
    return dict(DEFAULT)


def _save(data: dict) -> None:
    try:
        FILE.write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


def facts() -> list:
    with _LOCK:
        return list(_load()["facts"])


def add_fact(text: str) -> None:
    text = str(text).strip().rstrip(".")[:MAX_FACT_CHARS]
    if not text:
        return
    with _LOCK:
        data = _load()
        if text not in data["facts"]:
            data["facts"].append(text)
            data["facts"] = data["facts"][-MAX_FACTS:]
            _save(data)


def clear_facts() -> None:
    with _LOCK:
        data = _load()
        data["facts"] = []
        _save(data)


def style() -> str:
    with _LOCK:
        value = _load().get("style") or config.ANSWER_STYLE
    return value if value in ("short", "detailed") else "short"


def set_style(value: str) -> None:
    if value not in ("short", "detailed"):
        return
    with _LOCK:
        data = _load()
        data["style"] = value
        _save(data)


def save_routine(name: str, actions: list, question: str = "") -> str:
    """Save a plan under a name. Returns the clean name."""
    clean = " ".join(str(name).lower().split())[:40]
    if not clean:
        return ""
    with _LOCK:
        data = _load()
        data["routines"][clean] = {"actions": actions, "question": str(question)[:200]}
        _save(data)
    return clean


def get_routine(name: str):
    """Find a routine by name (exact, else the longest partial match). Returns a copy or None."""
    want = " ".join(str(name).lower().split())
    if not want:
        return None
    with _LOCK:
        routines = _load()["routines"]
    if want in routines:
        return dict(routines[want])
    matches = [key for key in routines if want in key or key in want]
    if matches:
        best = max(matches, key=len)
        return dict(routines[best])
    return None


def routines() -> dict:
    with _LOCK:
        return dict(_load()["routines"])


def export_memory(path: str) -> int:
    """Write facts, style and routines to a JSON file. Returns the number of routines."""
    with _LOCK:
        data = _load()
    Path(path).write_text(json.dumps(data, indent=1), encoding="utf-8")
    return len(data["routines"])


def import_memory(path: str) -> dict:
    """Load facts, style and routines from a JSON file and merge them in."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("That is not a memory file.")
    with _LOCK:
        current = _load()
        facts = data.get("facts") if isinstance(data.get("facts"), list) else []
        for fact in facts:
            fact = str(fact).strip()[:MAX_FACT_CHARS]
            if fact and fact not in current["facts"]:
                current["facts"].append(fact)
        current["facts"] = current["facts"][-MAX_FACTS:]
        routines = data.get("routines") if isinstance(data.get("routines"), dict) else {}
        for name, item in routines.items():
            if isinstance(item, dict) and isinstance(item.get("actions"), list):
                current["routines"][str(name)[:40]] = item
        if data.get("style") in ("short", "detailed"):
            current["style"] = data["style"]
        _save(current)
        return {"facts": len(current["facts"]), "routines": len(current["routines"])}


def delete_routine(name: str) -> bool:
    want = " ".join(str(name).lower().split())
    with _LOCK:
        data = _load()
        if want in data["routines"]:
            del data["routines"][want]
            _save(data)
            return True
    return False
