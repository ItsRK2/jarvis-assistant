# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Jarvis Setup: a small window that installs Jarvis for you.

Double-click install_jarvis.bat (or run: python installer.py).
It asks for your free API keys, makes the private Python folder, installs the
packages, writes .env, and downloads the free speech models. No terminal needed.
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parent
VENV = BASE / ".venv"
NVIDIA_URL = "https://build.nvidia.com"
GROQ_URL = "https://console.groq.com/keys"
NVIDIA_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"

BG = "#0f141b"
PANEL = "#182230"
FIELD = "#1f2b3a"
TEXT = "#e6edf5"
MUTED = "#93a4b8"
ACCENT = "#5ac8fa"
BLUE = "#1e88e5"
BLUE_HOVER = "#1971c2"
GOOD = "#5ddc8c"
WARN = "#ffcf6b"
BAD = "#ff7a7a"


class InstallError(Exception):
    """A problem to show the user on the install page."""


# ---------------------------------------------------------------- install logic


def set_env_value(text: str, key: str, value: str) -> str:
    """Put KEY=value in .env text: replace the (maybe commented) line, or add it."""
    pattern = re.compile(r"(?m)^#?\s*" + re.escape(key) + r"=.*$")
    line = f"{key}={value}"
    if pattern.search(text):
        return pattern.sub(lambda match: line, text, count=1)
    if not text.endswith("\n"):
        text += "\n"
    return text + line + "\n"


def write_env_file(base: Path, nvidia_key: str, backup_key: str = "") -> Path:
    """Create .env from .env.example and fill in the keys the user typed."""
    target = base / ".env"
    template = base / ".env.example"
    text = target.read_text(encoding="utf-8") if target.exists() else template.read_text(encoding="utf-8")
    text = set_env_value(text, "NVIDIA_API_KEY", nvidia_key.strip())
    if backup_key.strip():
        text = set_env_value(text, "BACKUP_API_KEY", backup_key.strip())
    target.write_text(text, encoding="utf-8")
    return target


def add_startup(base: Path, python_exe: Path) -> Path:
    """Add a small file to the Windows Startup folder, so Jarvis starts with Windows."""
    startup = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    startup.mkdir(parents=True, exist_ok=True)
    pythonw = Path(python_exe).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(python_exe)
    starter = startup / "Jarvis Assistant.cmd"
    starter.write_text(
        f'@echo off\r\ncd /d "{base}"\r\nstart "" "{pythonw}" assistant.py --control\r\n',
        encoding="utf-8",
    )
    return starter


def check_nvidia_key(key: str, model: str = NVIDIA_MODEL, timeout: int = 20):
    """Try a tiny text request. Returns (state, message); state is 'ok', 'bad' or 'unknown'."""
    request = urllib.request.Request(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        data=json.dumps(
            {"model": model, "messages": [{"role": "user", "content": "Say OK"}], "max_tokens": 5}
        ).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read(200)
        return "ok", "Your NVIDIA key works."
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return "bad", "NVIDIA says this key is wrong. Check that you copied the whole key (it starts with nvapi-)."
        if exc.code == 429:
            return "ok", "Your NVIDIA key works (the free service is busy right now, that is fine)."
        return "unknown", f"NVIDIA answered with error {exc.code}. I cannot test the key now, but you can continue."
    except Exception:
        return "unknown", "Could not reach NVIDIA to test the key. Check your internet. You can still continue."


def _run(cmd, base: Path, log):
    """Run one command quietly. Returns (ok, output)."""
    try:
        proc = subprocess.run(
            [str(part) for part in cmd],
            cwd=str(base),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        return False, str(exc)
    output = (proc.stdout or "").strip()
    if proc.returncode != 0 and output:
        log("Error details: " + " | ".join(output.splitlines()[-4:]), "bad")
    return proc.returncode == 0, output


def run_install(base: Path, nvidia_key: str, backup_key: str, startup: bool, log, step) -> None:
    """Do the whole install. Calls log(text, kind) and step(text) for progress. Raises InstallError."""
    python = base / ".venv" / "Scripts" / "python.exe"
    log("Welcome! I will set up Jarvis on this PC. This takes 2 to 5 minutes.", "")

    step("Testing your NVIDIA key...")
    state, message = check_nvidia_key(nvidia_key)
    if state == "bad":
        raise InstallError(message)  # shown once on the error line
    log(message, "warn" if state == "unknown" else "ok")

    step("Making the private Python folder (.venv)...")
    if python.exists():
        log("The .venv folder is already here, so I will use it.")
    else:
        ok, output = _run([sys.executable, "-m", "venv", str(VENV)], base, log)
        if not ok or not python.exists():
            raise InstallError("I could not make the Python folder. Details: " + output[-300:])
        log("Made .venv.", "ok")

    step("Installing the helper packages (1 to 3 minutes)...")
    log("This downloads about 200 MB the first time. Please wait...")
    ok, output = _run(
        [python, "-m", "pip", "install", "--disable-pip-version-check", "--progress-bar", "off", "-r", base / "requirements.txt"],
        base,
        log,
    )
    if not ok:
        raise InstallError("The package install failed. Check your internet, then press Back and try again.")
    log("Packages are installed.", "ok")

    step("Writing your settings file (.env)...")
    env_path = write_env_file(base, nvidia_key, backup_key)
    log(f"Saved your keys to {env_path.name}. They stay on this PC and are not shared.", "ok")
    if not backup_key.strip():
        log("No backup key: that is fine. You can add one to .env later.", "warn")

    step("Downloading the free wake word model...")
    ok, _output = _run(
        [python, "-c", "import openwakeword.utils as u; u.download_models(); print('WAKE READY')"], base, log
    )
    if ok:
        log("Wake word model ready.", "ok")
    else:
        log("The wake word model download failed. Run this installer again when you have internet.", "warn")

    step("Downloading the free speech model (about 480 MB, one time)...")
    code = (
        "import config; from faster_whisper import WhisperModel; "
        "WhisperModel(config.WHISPER_MODEL, device='cpu', compute_type='int8'); print('SPEECH READY')"
    )
    ok, output = _run([python, "-c", code], base, log)
    if not ok:
        raise InstallError("The speech model download failed. Check your internet and free disk space, then press Back and try again.")
    log("Speech model ready.", "ok")

    if startup:
        step("Adding Jarvis to Windows startup...")
        starter = add_startup(base, python)
        log(f"Added: {starter}", "ok")

    step("All done!")


# ---------------------------------------------------------------- window


def _center(window, width: int, height: int) -> None:
    window.update_idletasks()
    x = (window.winfo_screenwidth() - width) // 2
    y = max(0, (window.winfo_screenheight() - height) // 3)
    window.geometry(f"{width}x{height}+{x}+{y}")


def main() -> int:
    try:
        import tkinter as tk
    except Exception:
        print("Tkinter is missing. Install Python from https://python.org (it includes Tkinter), then run installer.py again.")
        return 1
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text on high-DPI screens
    except Exception:
        pass

    root = tk.Tk()
    root.title("Jarvis Setup")
    root.configure(bg=BG)
    root.resizable(False, False)
    _center(root, 640, 745)

    title_font = ("Segoe UI", 20, "bold")
    text_font = ("Segoe UI", 11)
    small_font = ("Segoe UI", 10)
    button_font = ("Segoe UI", 11, "bold")

    def make_button(parent, text, command, primary=True):
        button = tk.Button(
            parent,
            text=text,
            command=command,
            font=button_font,
            relief="flat",
            cursor="hand2",
            padx=18,
            pady=8,
            bd=0,
            bg=BLUE if primary else PANEL,
            fg="white",
            activebackground=BLUE_HOVER if primary else FIELD,
            activeforeground="white",
        )
        return button

    def make_link(parent, text, url):
        return tk.Button(
            parent,
            text=text,
            command=lambda: webbrowser.open(url),
            font=small_font,
            relief="flat",
            cursor="hand2",
            bd=0,
            bg=BG,
            fg=ACCENT,
            activebackground=BG,
            activeforeground="white",
        )

    def make_entry(parent, show=None):
        entry = tk.Entry(
            parent,
            font=text_font,
            bg=FIELD,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground="#2c3a4a",
            highlightcolor=ACCENT,
            show=show or "",
            width=44,
        )
        return entry

    pages = {}

    def show(name: str) -> None:
        for page_name, page in pages.items():
            if page_name == name:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()

    # ---------------- page 0: edit warning
    page0 = tk.Frame(root, bg=BG, padx=38, pady=30)
    pages["notice"] = page0
    tk.Label(page0, text="Read this first", font=title_font, bg=BG, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        page0,
        text="Jarvis is Copyright (c) 2026 ItsRK2. All rights reserved.",
        font=text_font,
        bg=BG,
        fg=WARN,
        anchor="w",
        justify="left",
        wraplength=550,
    ).pack(fill="x", pady=(14, 10))
    tk.Label(
        page0,
        text="You may run Jarvis and share the official link or zip.\n"
        "You are NOT permitted to edit, change, or republish any of its files.\n"
        "If you edit any file, your copy is no longer the official Jarvis.\n\n"
        "See the LICENSE file for the full terms.",
        font=text_font,
        bg=BG,
        fg=TEXT,
        anchor="w",
        justify="left",
        wraplength=550,
    ).pack(fill="x", pady=(0, 22))

    ack_var = tk.BooleanVar(value=False)
    continue_button = make_button(page0, "Continue", lambda: show("keys"))
    continue_button.configure(state="disabled")
    tk.Checkbutton(
        page0,
        text="I acknowledge that I am not permitted to edit these files.",
        variable=ack_var,
        command=lambda: continue_button.configure(state="normal" if ack_var.get() else "disabled"),
        font=text_font,
        bg=BG,
        fg=TEXT,
        selectcolor=PANEL,
        activebackground=BG,
        activeforeground=TEXT,
        wraplength=520,
        justify="left",
        anchor="w",
    ).pack(fill="x", pady=(0, 24))
    continue_button.pack(side="left")

    # ---------------- page 1: keys
    page1 = tk.Frame(root, bg=BG, padx=38, pady=22)
    pages["keys"] = page1
    tk.Label(page1, text="Set up Jarvis", font=title_font, bg=BG, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        page1,
        text="Jarvis is a free voice assistant for Windows. It answers questions about your screen, out loud.\n"
        "Paste your keys below and press Install. Jarvis makes everything else for you.",
        font=text_font,
        bg=BG,
        fg=MUTED,
        justify="left",
        anchor="w",
        wraplength=550,
    ).pack(fill="x", pady=(6, 16))

    nvidia_row = tk.Frame(page1, bg=BG)
    nvidia_row.pack(fill="x")
    tk.Label(nvidia_row, text="NVIDIA API key", font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(side="left")
    make_link(nvidia_row, "Get a free key  ↗", NVIDIA_URL).pack(side="right")
    nvidia_entry = tk.Entry(
        page1,
        font=text_font,
        bg=FIELD,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        highlightthickness=1,
        highlightbackground="#2c3a4a",
        highlightcolor=ACCENT,
        show="•",
        width=58,
    )
    nvidia_entry.pack(fill="x", ipady=7, pady=(8, 4))
    tk.Label(
        page1,
        text="Needed. It starts with nvapi-. Free from build.nvidia.com.",
        font=small_font,
        bg=BG,
        fg=MUTED,
        anchor="w",
        wraplength=550,
        justify="left",
    ).pack(fill="x")

    groq_row = tk.Frame(page1, bg=BG)
    groq_row.pack(fill="x", pady=(14, 0))
    tk.Label(groq_row, text="Backup key (Groq) — optional", font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(side="left")
    make_link(groq_row, "Get a free key  ↗", GROQ_URL).pack(side="right")
    groq_entry = tk.Entry(
        page1,
        font=text_font,
        bg=FIELD,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        highlightthickness=1,
        highlightbackground="#2c3a4a",
        highlightcolor=ACCENT,
        show="•",
        width=58,
    )
    groq_entry.pack(fill="x", ipady=7, pady=(8, 4))
    tk.Label(
        page1,
        text="Used when NVIDIA has a problem. It starts with gsk_. You can add it later.",
        font=small_font,
        bg=BG,
        fg=MUTED,
        anchor="w",
        wraplength=550,
        justify="left",
    ).pack(fill="x")

    show_keys = tk.BooleanVar(value=False)
    startup_var = tk.BooleanVar(value=False)

    options = tk.Frame(page1, bg=BG)
    options.pack(fill="x", pady=(14, 0))
    tk.Checkbutton(
        options,
        text="Show keys",
        variable=show_keys,
        command=lambda: [
            nvidia_entry.configure(show="" if show_keys.get() else "•"),
            groq_entry.configure(show="" if show_keys.get() else "•"),
        ],
        font=small_font,
        bg=BG,
        fg=TEXT,
        selectcolor=PANEL,
        activebackground=BG,
        activeforeground=TEXT,
    ).pack(side="left")
    tk.Checkbutton(
        options,
        text="Start Jarvis when Windows starts",
        variable=startup_var,
        font=small_font,
        bg=BG,
        fg=TEXT,
        selectcolor=PANEL,
        activebackground=BG,
        activeforeground=TEXT,
    ).pack(side="right")

    keys_error = tk.Label(page1, text="", font=small_font, bg=BG, fg=BAD, anchor="w", wraplength=550, justify="left")
    keys_error.pack(fill="x", pady=(10, 0))

    # ---------------- page 2: progress
    page2 = tk.Frame(root, bg=BG, padx=38, pady=30)
    pages["install"] = page2
    tk.Label(page2, text="Installing Jarvis", font=title_font, bg=BG, fg=TEXT, anchor="w").pack(fill="x")
    step_label = tk.Label(page2, text="Starting...", font=text_font, bg=BG, fg=ACCENT, anchor="w")
    step_label.pack(fill="x", pady=(8, 10))
    bar = tk.Canvas(page2, height=6, bg=FIELD, highlightthickness=0)
    bar.pack(fill="x")
    bar_fill = bar.create_rectangle(0, 0, 60, 6, fill=ACCENT, outline="")

    log_box = tk.Text(
        page2,
        height=15,
        font=("Consolas", 10),
        bg=PANEL,
        fg=TEXT,
        relief="flat",
        wrap="word",
        padx=12,
        pady=10,
        insertbackground=TEXT,
        highlightthickness=0,
    )
    log_box.pack(fill="both", expand=True, pady=(14, 12))
    log_box.tag_configure("ok", foreground=GOOD)
    log_box.tag_configure("warn", foreground=WARN)
    log_box.tag_configure("bad", foreground=BAD)
    log_box.configure(state="disabled")

    actions2 = tk.Frame(page2, bg=BG)
    actions2.pack(fill="x")
    back_button = make_button(actions2, "Back", lambda: show("keys"), primary=False)
    back_button.pack(side="right")
    back_button.configure(state="disabled")
    close_button = make_button(actions2, "Quit", root.destroy, primary=False)
    close_button.pack(side="right", padx=(0, 10))

    # ---------------- page 3: done
    page3 = tk.Frame(root, bg=BG, padx=38, pady=30)
    pages["done"] = page3
    tk.Label(page3, text="Jarvis is ready!", font=title_font, bg=BG, fg=GOOD, anchor="w").pack(fill="x")
    tk.Label(
        page3,
        text="Everything is installed. Say \"Hey Jarvis\" after you start it, wait for the beep, then ask.\n\n"
        "Useful keys while it runs:\n"
        "   F9   hold to talk (no wake word needed)\n"
        "   F12  stop the voice or the screen actions at once\n\n"
        "Each friend needs their own free key. Do not share your .env file.",
        font=text_font,
        bg=BG,
        fg=MUTED,
        justify="left",
        anchor="w",
    ).pack(fill="x", pady=(12, 26))

    def start_jarvis() -> None:
        python = BASE / ".venv" / "Scripts" / "python.exe"
        try:
            subprocess.Popen([str(python), "assistant.py", "--control"], cwd=str(BASE))
        except OSError:
            pass
        root.destroy()

    start_button = make_button(page3, "Start Jarvis", start_jarvis)
    start_button.pack(side="left")
    make_button(page3, "Close", root.destroy, primary=False).pack(side="left", padx=(12, 0))

    # ---------------- thread communication
    messages = queue.Queue()

    def append_log(text: str, kind: str = "") -> None:
        log_box.configure(state="normal")
        log_box.insert("end", text.rstrip() + "\n", kind)
        log_box.see("end")
        log_box.configure(state="disabled")

    bar_pos = 0

    def animate() -> None:
        nonlocal bar_pos
        width = max(bar.winfo_width(), 1)
        bar_pos = (bar_pos + 3) % (width + 80)
        bar.coords(bar_fill, bar_pos - 80, 0, bar_pos, 6)
        if pages["install"].winfo_ismapped():
            root.after(25, animate)

    def poll() -> None:
        try:
            while True:
                kind, payload = messages.get_nowait()
                if kind == "step":
                    step_label.configure(text=payload)
                elif kind == "log":
                    append_log(*payload)
                elif kind == "done":
                    step_label.configure(text="All done!")
                    show("done")
                elif kind == "fail":
                    step_label.configure(text="Something went wrong", fg=BAD)
                    append_log("", "")
                    append_log(payload, "bad")
                    back_button.configure(state="normal")
                    close_button.pack(side="right")
        except queue.Empty:
            pass
        root.after(80, poll)

    def install_worker(nvidia_key: str, backup_key: str, startup: bool) -> None:
        def log(text, kind=""):
            messages.put(("log", (str(text), kind)))

        def step(text):
            messages.put(("step", str(text)))

        try:
            run_install(BASE, nvidia_key, backup_key, startup, log, step)
            messages.put(("done", None))
        except InstallError as exc:
            messages.put(("fail", str(exc)))
        except Exception as exc:  # unexpected: still show something readable
            messages.put(("fail", f"Something unexpected happened: {type(exc).__name__}: {exc}"))

    def start_install() -> None:
        nvidia_key = nvidia_entry.get().strip()
        backup_key = groq_entry.get().strip()
        if not nvidia_key:
            keys_error.configure(text="Please paste your NVIDIA API key. It is free from build.nvidia.com.")
            return
        if not nvidia_key.startswith("nvapi-"):
            keys_error.configure(text="An NVIDIA key starts with nvapi-. Check your paste (press Show keys to see it).")
            return
        if backup_key and not backup_key.startswith("gsk_"):
            keys_error.configure(text="A Groq backup key starts with gsk_. Fix it, or leave the backup box empty.")
            return
        keys_error.configure(text="")
        log_box.configure(state="normal")
        log_box.delete("1.0", "end")
        log_box.configure(state="disabled")
        step_label.configure(text="Starting...", fg=ACCENT)
        back_button.configure(state="disabled")
        close_button.pack_forget()
        show("install")
        bar_pos = 0
        root.after(25, animate)
        threading.Thread(target=install_worker, args=(nvidia_key, backup_key, bool(startup_var.get())), daemon=True).start()

    make_button(page1, "Install Jarvis", start_install).pack(side="left")
    tk.Label(page1, text="Windows only. Needs internet. Free.", font=small_font, bg=BG, fg=MUTED).pack(
        side="right", pady=(4, 0)
    )

    show("notice")
    root.after(80, poll)
    try:
        root.iconname("Jarvis Setup")
    except Exception:
        pass
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
