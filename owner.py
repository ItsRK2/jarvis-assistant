# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Owner lock: only the owner (with the password) can seal a copy of Jarvis.

Jarvis is public to read and run, but the copyright stays with ItsRK2 (see LICENSE).
This file adds a light edit shield: every code file has a fingerprint, and the
fingerprint list is made with the owner password.

On start, Jarvis compares the files with the fingerprints. If a file changed,
Jarvis prints: "this copy of Jarvis was changed. It is not the official copy."

Owner commands:
    python owner.py setup   # first time: choose the password (typed hidden), then seal
    python owner.py seal    # after you change files: seal again (asks the password)
    python owner.py check   # show if this copy is the sealed official one

Limit (be clear about it): the code is public text. A person can still edit a
copy and delete this check. The LICENSE gives the owner the legal right. This
check stops casual edits and tells users when a copy is not the official one.
"""
import getpass
import hashlib
import json
import secrets
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
LOCK_FILE = BASE / "owner_lock.json"  # salt + password hash (safe to share)
SEAL_FILE = BASE / "owner_seal.json"  # file fingerprints (safe to share)
OWNER = "ItsRK2"
ROUNDS = 200_000
MIN_LENGTH = 8
PATTERNS = ("*.py", "*.bat")
EXTRA_FILES = ("requirements.txt", "LICENSE", "README.md", ".env.example")
SKIP = {"owner_lock.json", "owner_seal.json", "make_zip.py"}


def protected_files(base: Path = BASE) -> list:
    """Relative paths of the files the seal covers, sorted."""
    found = set()
    for pattern in PATTERNS:
        for path in base.glob(pattern):
            if path.is_file() and path.name not in SKIP:
                found.add(path.name)
    for name in EXTRA_FILES:
        if (base / name).is_file():
            found.add(name)
    return sorted(found)


def _hash(password: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), ROUNDS).hex()


def _fingerprints(base: Path = BASE) -> dict:
    return {
        name: hashlib.sha256((base / name).read_bytes()).hexdigest() for name in protected_files(base)
    }


def has_password(base: Path = BASE) -> bool:
    return (base / LOCK_FILE.name).exists()


def set_password(password: str, base: Path = BASE) -> None:
    """Store a new owner password as a salted hash."""
    if len(password) < MIN_LENGTH:
        raise ValueError(f"Use at least {MIN_LENGTH} characters.")
    salt = secrets.token_hex(16)
    (base / LOCK_FILE.name).write_text(
        json.dumps({"owner": OWNER, "salt": salt, "hash": _hash(password, salt), "rounds": ROUNDS}, indent=1),
        encoding="utf-8",
    )


def is_owner(password: str, base: Path = BASE) -> bool:
    try:
        data = json.loads((base / LOCK_FILE.name).read_text(encoding="utf-8"))
        return secrets.compare_digest(_hash(password, data["salt"]), data["hash"])
    except (OSError, ValueError, KeyError):
        return False


def seal_copy(password: str, base: Path = BASE) -> bool:
    """Write the fingerprint file. Needs the owner password. Returns False when the password is wrong."""
    if not has_password(base) or not is_owner(password, base):
        return False
    seal = {"owner": OWNER, "notice": "Only ItsRK2 may change Jarvis. See LICENSE.", "files": _fingerprints(base)}
    (base / SEAL_FILE.name).write_text(json.dumps(seal, indent=1, sort_keys=True), encoding="utf-8")
    return True


def check_copy(base: Path = BASE):
    """Compare the files with the seal. Returns (state, changed_files).

    state: "official" (matches the seal), "modified" (files differ), or "unsigned" (no seal yet).
    """
    seal_path = base / SEAL_FILE.name
    if not seal_path.exists():
        return "unsigned", []
    try:
        seal = json.loads(seal_path.read_text(encoding="utf-8"))
        expected = seal["files"]
    except (OSError, ValueError, KeyError):
        return "modified", []
    actual = _fingerprints(base)
    changed = sorted(name for name in set(expected) | set(actual) if expected.get(name) != actual.get(name))
    return ("official" if not changed else "modified"), changed


def _ask(prompt: str) -> str:
    return getpass.getpass(prompt)


def main() -> int:
    command = (sys.argv[1] if len(sys.argv) > 1 else "check").lower()
    if command == "setup":
        if has_password():
            print("A password is already set. Use: python owner.py seal")
            return 1
        first = _ask(f"New owner password ({MIN_LENGTH}+ characters): ")
        second = _ask("Type it again: ")
        if first != second:
            print("The two passwords do not match.")
            return 1
        try:
            set_password(first)
        except ValueError as exc:
            print(exc)
            return 1
        seal_copy(first)
        print("Password saved and every code file sealed.")
        print("Now commit and push owner_lock.json and owner_seal.json.")
        return 0
    if command == "seal":
        if not has_password():
            print("No password yet. Run: python owner.py setup")
            return 1
        password = _ask("Owner password: ")
        if not seal_copy(password):
            print("Wrong password. Nothing changed.")
            return 1
        print("Sealed: this copy is now the official one.")
        return 0
    if command == "check":
        state, changed = check_copy()
        if state == "official":
            print("Official copy: every file matches the owner's seal.")
        elif state == "modified":
            print("Changed copy. Only ItsRK2 may change Jarvis (see LICENSE).")
            print("Different files: " + ", ".join(changed))
        else:
            print("Not sealed yet. The owner runs: python owner.py setup")
        return 0
    print("Use: python owner.py setup | seal | check")
    return 1


if __name__ == "__main__":
    sys.exit(main())
