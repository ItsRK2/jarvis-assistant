# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Settings for the screen assistant. Values come from .env or the environment."""
import os
from pathlib import Path

from dotenv import load_dotenv

# Keep the console clean when the speech model downloads (Hugging Face warnings).
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _int(name, default):
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


def _device():
    raw = os.getenv("INPUT_DEVICE", "").strip()
    if raw == "":
        return None
    return int(raw) if raw.lstrip("-").isdigit() else raw


# NVIDIA API (free key from https://build.nvidia.com)
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "").strip()
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").strip().rstrip("/")
VISION_MODEL = os.getenv("VISION_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b").strip()
# "none" turns off slow "thinking" for faster answers. Empty string sends no such field.
REASONING_EFFORT = os.getenv("REASONING_EFFORT", "none").strip()

# Free backup vision service, used only when NVIDIA fails (example: Groq, free key at https://console.groq.com/keys)
BACKUP_API_KEY = os.getenv("BACKUP_API_KEY", "").strip()
BACKUP_BASE_URL = os.getenv("BACKUP_BASE_URL", "https://api.groq.com/openai/v1").strip().rstrip("/")
BACKUP_MODEL = os.getenv("BACKUP_MODEL", "qwen/qwen3.8-27b").strip()


def _extras():
    """Extra free providers from .env: any OpenAI-compatible URL, key and model, as many as you like.

    Example: EXTRA_1_KEY=... EXTRA_1_URL=https://openrouter.ai/api/v1 EXTRA_1_MODEL=google/gemini-2.5-flash
    Add EXTRA_1_VISION=0 when the model cannot read pictures (it will get the text only).
    Add EXTRA_1_REASONING=none to turn off slow "thinking" on models that support it.
    """
    items = []
    for name, value in os.environ.items():
        if not (name.startswith("EXTRA_") and name.endswith("_KEY") and value.strip()):
            continue
        prefix = name[: -len("_KEY")]
        url = os.getenv(prefix + "_URL", "").strip().rstrip("/")
        model = os.getenv(prefix + "_MODEL", "").strip()
        if not url or not model:
            continue
        tail = prefix.rsplit("_", 1)[-1]
        order = int(tail) if tail.isdigit() else 999
        vision = os.getenv(prefix + "_VISION", "1").strip() != "0"
        reasoning = os.getenv(prefix + "_REASONING", "").strip()
        entry = {"name": prefix.lower().replace("_", "-"), "url": url, "key": value.strip(), "model": model, "vision": vision}
        if reasoning:
            entry["reasoning"] = reasoning
        items.append((order, prefix, entry))
    items.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in items]


EXTRA_PROVIDERS = _extras()

# Voice
# Wake word engine: "porcupine" (any phrase, needs a free Picovoice key) or "openwakeword" (built-in phrases only)
WAKE_ENGINE = os.getenv("WAKE_ENGINE", "openwakeword").strip().lower() or "openwakeword"
# Phrase used by Porcupine (trained into WAKE_MODEL_FILE by `python assistant.py --wake-setup`)
WAKE_PHRASE = os.getenv("WAKE_PHRASE", "Hey Rossi").strip() or "Hey Rossi"
PICOVOICE_ACCESS_KEY = os.getenv("PICOVOICE_ACCESS_KEY", "").strip()
WAKE_MODEL_FILE = BASE_DIR / (os.getenv("WAKE_MODEL_FILE", "hey_rossi.ppn").strip() or "hey_rossi.ppn")
# openWakeWord phrase (only used when WAKE_ENGINE=openwakeword): hey_jarvis, alexa, hey_mycroft, hey_rhasspy
WAKE_WORD = os.getenv("WAKE_WORD", "hey_jarvis").strip()
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small.en").strip()
VOICE_RATE = _int("VOICE_RATE", 1)
INPUT_DEVICE = _device()
# Voice output. "edge" = natural online voices (free, needs internet); "sapi" = Windows built-in (offline).
TTS_ENGINE = os.getenv("TTS_ENGINE", "edge").strip().lower() or "edge"
# Jarvis-like British male. Other good ones: en-US-AndrewNeural, en-US-ChristopherNeural, en-US-BrianNeural
TTS_VOICE = os.getenv("TTS_VOICE", "en-GB-OliverNeural").strip() or "en-GB-OliverNeural"
# Small status box on the screen: 1 = on, 0 = off
OVERLAY = _int("OVERLAY", 1)
# Global stop key for screen control (pynput key name: f12, f9, esc, pause, ...)
STOP_KEY = os.getenv("STOP_KEY", "f12").strip().lower() or "f12"
# Push-to-talk key: press it to talk without the wake word ("off" turns it off)
PTT_KEY = os.getenv("PTT_KEY", "f9").strip().lower() or "f9"
# Answer style: "short" (1-3 sentences) or "detailed" (up to 5)
ANSWER_STYLE = os.getenv("ANSWER_STYLE", "short").strip().lower() or "short"
# Control mode: after your first yes, keep going without asking again (1 = yes, 0 = ask every round)
AUTO_CONTINUE = _int("AUTO_CONTINUE", 1)
# Control mode: most rounds for one request
MAX_ROUNDS = _int("MAX_ROUNDS", 3)

# Which monitor to look at (1 = main, 2 = second monitor)
SCREEN_MONITOR = _int("SCREEN_MONITOR", 1)

# Screen picture sent to the model
SCREEN_MAX_WIDTH = _int("SCREEN_MAX_WIDTH", 1280)
SCREEN_JPEG_QUALITY = _int("SCREEN_JPEG_QUALITY", 70)

# How many past questions and answers the model can remember
HISTORY_TURNS = 4

# Speed: use the fast backup model (Groq) for planning first when a backup key is set (1 = yes, 0 = no)
FAST_PLANNER = _int("FAST_PLANNER", 1)
# After a service fails, skip it for this many seconds
PROVIDER_COOLDOWN = _int("PROVIDER_COOLDOWN", 300)
# Game helper: number of small rounds with one yes (on with the --game flag)
GAME_ROUNDS = _int("GAME_ROUNDS", 15)
GAME_MODE = False  # set by --game or by a voice command
CONTROL_MODE = False  # set at start; a voice command can change it

# Spoken lines. Change them in .env if you like.
GREETING = os.getenv("GREETING", "Greetings sir, all systems online.").strip()
