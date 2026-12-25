# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""One-step setup for a Windows PC.

Run:  python setup.py            (first time: packages + models + .env)
      python setup.py --startup  (also start the assistant when Windows starts)
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
VENV = BASE / ".venv"
VPY = VENV / "Scripts" / "python.exe"


def run(cmd) -> None:
    print(">", " ".join(str(part) for part in cmd))
    subprocess.check_call([str(part) for part in cmd], cwd=str(BASE))


def add_startup() -> None:
    startup = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    startup.mkdir(parents=True, exist_ok=True)
    pythonw = VPY.parent / "pythonw.exe"
    starter = startup / "Jarvis Assistant.cmd"
    starter.write_text(
        f'@echo off\r\ncd /d "{BASE}"\r\nstart "" "{pythonw}" assistant.py --control\r\n',
        encoding="utf-8",
    )
    print("Added to Windows startup:", starter)


def main() -> int:
    parser = argparse.ArgumentParser(description="Install the assistant on this PC.")
    parser.add_argument("--startup", action="store_true", help="start the assistant when Windows starts")
    args = parser.parse_args()

    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is needed. Install it from https://python.org")
        return 1

    if not VPY.exists():
        run([sys.executable, "-m", "venv", VENV])
    run([VPY, "-m", "pip", "install", "-r", BASE / "requirements.txt"])

    env_file = BASE / ".env"
    if not env_file.exists():
        env_file.write_text((BASE / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
        print("Created .env. Put your free NVIDIA key in it (NVIDIA_API_KEY=...).")

    print("Downloading the free wake word and speech models (one time, about 600 MB) ...")
    run([VPY, "-c", "import openwakeword.utils as u; u.download_models()"])
    run(
        [
            VPY,
            "-c",
            "import config; from faster_whisper import WhisperModel; "
            "WhisperModel(config.WHISPER_MODEL, device='cpu', compute_type='int8'); print('speech model ready')",
        ]
    )

    if args.startup:
        add_startup()

    print()
    print("Done. Run: .venv\\Scripts\\python assistant.py --check")
    print("Then:     run.bat  (or  .venv\\Scripts\\python assistant.py --control)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
