# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Build a clean jarvis-assistant.zip for sharing. No .env, no .venv, no memory, no keys.

Run:  python make_zip.py
"""
import re
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "jarvis-assistant.zip"
EXTRAS = ("LICENSE", "README.md", ".env.example", ".gitignore", "owner_lock.json", "owner_seal.json")
SKIP = ("make_zip.py", ".env", "memory.json", "actions.log", OUT.name)


def main() -> int:
    names = []
    for path in sorted(BASE.iterdir()):
        if not path.is_file() or path.name in SKIP:
            continue
        if path.suffix in (".py", ".txt", ".bat", ".md") or path.name in EXTRAS:
            names.append(path.name)
    if "README.md" not in names or ".env.example" not in names:
        print("Stop: run make_zip.py inside the repo folder (README.md and .env.example must be there).")
        return 1

    # Safety: a key must never go into a shared zip. (Patterns need a long key body,
    # so help text like "starts with nvapi-" does not count.)
    key_pattern = re.compile(r"(nvapi-[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9]{20,}|sk-or-v1-[A-Za-z0-9]{20,}|csk-[A-Za-z0-9]{20,})")
    for name in names:
        text = (BASE / name).read_text(encoding="utf-8", errors="ignore")
        if key_pattern.search(text):
            print(f"Stop: {name} looks like it has an API key in it. Remove it first.")
            return 1

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(BASE / name, f"jarvis-assistant/{name}")
    print(f"Built {OUT.name}: {len(names)} files")
    for name in names:
        print("  " + name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
