# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Safe screen control: run a confirmed plan of actions on the real mouse and keyboard.

Actions are keyboard-first, because the vision model cannot point at pixels well:
- click by visible text label (found with on-device OCR), never by guessed coordinates
- type, press keys, hotkeys, scroll, wait
- launch an app by name, switch to an open window by title

A global stop key (F12 by default, set STOP_KEY in .env) stops the plan at once.
"""
import base64
import io
import re
import subprocess
import time
import webbrowser

import config
import keys

MAX_ACTIONS = 10
MAX_TYPE_CHARS = 500

ALLOWED_KEYS = {
    "win": "cmd",
    "enter": "enter",
    "tab": "tab",
    "esc": "esc",
    "escape": "esc",
    "backspace": "backspace",
    "delete": "delete",
    "del": "delete",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "home": "home",
    "end": "end",
    "pageup": "page_up",
    "page_up": "page_up",
    "pagedown": "page_down",
    "page_down": "page_down",
    "space": "space",
    "volup": "media_volume_up",
    "volumeup": "media_volume_up",
    "voldown": "media_volume_down",
    "volumedown": "media_volume_down",
    "mute": "media_volume_mute",
    "playpause": "media_play_pause",
    "nextsong": "media_next",
    "prevsong": "media_previous",
}

MODIFIERS = {"ctrl": "ctrl", "control": "ctrl", "alt": "alt", "shift": "shift", "win": "cmd"}

NO_WORDS = {"no", "nope", "nah", "cancel", "stop", "abort", "dont", "don't", "never"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "affirmative"}
YES_PHRASES = ("go ahead", "do it", "run it", "go for it", "please do")

# Steps with these words need a fresh "yes" every round, even in auto-continue mode.
RISKY_WORDS = (
    "delete",
    "erase",
    "uninstall",
    "format disk",
    "buy",
    "purchase",
    "checkout",
    "payment",
    "send money",
    "transfer",
    "password",
    "credit card",
    "cvv",
    "bank",
)

_ocr = None


def is_yes(text) -> bool:
    """True only for a clear spoken 'yes'. Anything else counts as no."""
    if not text:
        return False
    words = re.findall(r"[a-z']+", text.lower())
    if any(word in NO_WORDS for word in words):
        return False
    if any(word in YES_WORDS for word in words):
        return True
    joined = " ".join(words)
    return any(phrase in joined for phrase in YES_PHRASES)


def is_risky(actions) -> bool:
    """True when a plan touches a risky word (delete, buy, pay, password, ...)."""
    for action in actions:
        blob = " ".join(str(value).lower() for value in action.values() if isinstance(value, str))
        for action_key in action.get("mods", []) or []:
            blob += " " + str(action_key).lower()
        if "delete" in action.get("key", "") and "shift" in (action.get("mods") or []):
            return True
        if any(word in blob for word in RISKY_WORDS):
            return True
    return False


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean_name(name) -> str:
    """App or window name: letters, digits, spaces and a few marks only."""
    text = str(name or "").strip()
    if not re.fullmatch(r"[\w .+\-]{1,60}", text):
        return ""
    if ".." in text or "/" in text or "\\" in text:
        return ""
    return text


def clean_actions(raw) -> list:
    """Keep only well-formed actions from the allowed list. At most MAX_ACTIONS."""
    actions = []
    for item in (raw or [])[:MAX_ACTIONS]:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("action", "")).strip().lower()
        if kind == "click":
            label = str(item.get("text", "")).strip()[:80]
            if label:
                actions.append({"action": "click", "text": label})
        elif kind == "type":
            text = str(item.get("text", ""))[:MAX_TYPE_CHARS]
            if text:
                actions.append({"action": "type", "text": text})
        elif kind == "press":
            key = ALLOWED_KEYS.get(str(item.get("key", "")).strip().lower())
            if key:
                actions.append({"action": "press", "key": key})
        elif kind == "hotkey":
            parts = item.get("keys")
            if isinstance(parts, str):
                parts = parts.replace("+", " ").split()
            if isinstance(parts, list) and 2 <= len(parts) <= 4:
                mods = []
                key = None
                ok = True
                for part in parts:
                    name = str(part).strip().lower()
                    if name in MODIFIERS:
                        mods.append(MODIFIERS[name])
                    elif key is None and (name in ALLOWED_KEYS or re.fullmatch(r"[a-z0-9]", name)):
                        key = ALLOWED_KEYS.get(name, name)
                    else:
                        ok = False
                        break
                if ok and mods and key and not ("shift" in mods and key == "delete"):
                    actions.append({"action": "hotkey", "mods": mods, "key": key})
        elif kind == "url":
            url = str(item.get("url", "")).strip()
            if re.fullmatch(r"https?://[^\s\"'<>]{4,300}", url):
                actions.append({"action": "url", "url": url})
            elif re.fullmatch(r"[a-z0-9][a-z0-9.\-]{1,80}\.[a-z]{2,10}(/\S{0,200})?", url, re.I):
                actions.append({"action": "url", "url": "https://" + url})
        elif kind == "scroll":
            amount = _num(item.get("amount"))
            if amount is not None:
                steps = int(max(-5, min(5, amount)))
                if steps:
                    actions.append({"action": "scroll", "amount": steps})
        elif kind == "wait":
            secs = _num(item.get("seconds"))
            if secs is not None and secs > 0:
                actions.append({"action": "wait", "seconds": max(0.1, min(5.0, secs))})
        elif kind == "launch":
            name = _clean_name(item.get("name"))
            if name:
                actions.append({"action": "launch", "name": name})
        elif kind == "focus":
            title = _clean_name(item.get("title"))
            if title:
                actions.append({"action": "focus", "title": title})
    return actions


def describe(action: dict) -> str:
    """Short readable form of one action, used in the plan text and overlay."""
    kind = action["action"]
    if kind == "click":
        return f"click '{action['text']}'"
    if kind == "type":
        text = action["text"]
        shown = text if len(text) <= 40 else text[:40] + "..."
        return f"type '{shown}'"
    if kind == "press":
        return "press " + action["key"].replace("_", " ")
    if kind == "hotkey":
        return "press " + "+".join(action["mods"] + [action["key"]])
    if kind == "scroll":
        return "scroll up" if action["amount"] > 0 else "scroll down"
    if kind == "url":
        return f"open {action['url']}"
    if kind == "launch":
        return f"open {action['name']}"
    if kind == "focus":
        return f"switch to the '{action['title']}' window"
    return f"wait {action['seconds']:g} seconds"


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def find_text(label: str):
    """Find a visible text on the screen with on-device OCR. Returns real (x, y) or None."""
    global _ocr
    from PIL import Image

    import screen

    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR

        _ocr = RapidOCR()
    image_b64, size = screen.grab_screen_ex()
    image = Image.open(io.BytesIO(base64.b64decode(image_b64))).convert("RGB")
    result, _ = _ocr(image)
    want = _norm(label)
    if not want:
        return None
    best_rank = None
    best_box = None
    for box, text, score in result or []:
        have = _norm(text)
        if not have:
            continue
        if have == want:
            rank = 3
        elif want in have:
            rank = 2
        elif have in want and len(have) >= 3:
            rank = 1
        else:
            continue
        key = (rank, float(score))
        if best_rank is None or key > best_rank:
            best_rank = key
            best_box = box
    if best_box is None:
        return None
    cx = sum(point[0] for point in best_box) / 4.0
    cy = sum(point[1] for point in best_box) / 4.0
    return (
        size["left"] + cx / image.width * size["width"],
        size["top"] + cy / image.height * size["height"],
    )


def screen_text() -> str:
    """All visible text on the screen, lower case, letters and digits only."""
    global _ocr
    from PIL import Image

    import screen

    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR

        _ocr = RapidOCR()
    image_b64, _ = screen.grab_screen_ex()
    image = Image.open(io.BytesIO(base64.b64decode(image_b64))).convert("RGB")
    result, _ = _ocr(image)
    return "".join(_norm(text) for _, text, _ in (result or []))


def typed_text_missing(actions) -> bool:
    """True when a 'type' step ran but its text cannot be seen on the screen (checked with OCR)."""
    texts = [a["text"] for a in actions if a.get("action") == "type"]
    if not texts:
        return False
    probe = _norm(texts[-1])[-16:]
    if not probe:
        return False
    try:
        return probe not in screen_text()
    except Exception:
        return False


class Controller:
    """Moves the real mouse and keyboard. Listens for the stop key all the time."""

    def __init__(self):
        from pynput import keyboard, mouse

        self._mouse_mod = mouse
        self._key_mod = keyboard
        self.mouse = mouse.Controller()
        self.keyboard = keyboard.Controller()
        self._target_title = None  # window to focus before typing (from the last launch or focus step)
        keys.stop_pressed()  # make sure the shared stop-key listener is running

    @property
    def stopped(self) -> bool:
        return keys.stop_pressed()

    def stop(self) -> None:
        pass

    def close(self) -> None:
        pass

    def _key(self, name: str):
        key = getattr(self._key_mod.Key, name, None)
        if key is not None:
            return key
        return name

    def _log(self, index: int, action: dict) -> None:
        """Add one line to actions.log next to the app."""
        try:
            path = config.BASE_DIR / "actions.log"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} #{index + 1} {describe(action)}\n")
        except OSError:
            pass

    def run(self, actions: list, on_step=None, hide_overlay=None) -> str:
        """Run the actions in order. Returns 'done', 'stopped', or 'failed: <reason>'."""
        keys.clear_stop()
        for index, action in enumerate(actions):
            if self.stopped:
                return "stopped"
            if on_step:
                on_step(index, action)
            self._log(index, action)
            kind = action["action"]
            if kind == "click":
                if hide_overlay:
                    hide_overlay()
                time.sleep(0.15)
                point = find_text(action["text"])
                if point is None:
                    return f"failed: I could not find '{action['text']}' on the screen."
                self.mouse.position = point
                time.sleep(0.08)
                self.mouse.click(self._mouse_mod.Button.left)
            elif kind == "type":
                if self._target_title:
                    self._focus(self._target_title)  # make sure the text goes into the right window
                    time.sleep(0.1)
                # One character at a time with a short pause: fast typing can drop letters in some apps.
                for char in action["text"]:
                    if self.stopped:
                        return "stopped"
                    self.keyboard.type(char)
                    time.sleep(0.02)
            elif kind == "press":
                key = self._key(action["key"])
                self.keyboard.press(key)
                self.keyboard.release(key)
            elif kind == "hotkey":
                combo = [self._key(name) for name in action["mods"]] + [self._key(action["key"])]
                for key in combo:
                    self.keyboard.press(key)
                for key in reversed(combo):
                    self.keyboard.release(key)
            elif kind == "scroll":
                self.mouse.scroll(0, action["amount"])
            elif kind == "wait":
                end = time.time() + action["seconds"]
                while time.time() < end and not self.stopped:
                    time.sleep(0.05)
            elif kind == "url":
                webbrowser.open(action["url"])
            elif kind == "launch":
                subprocess.Popen(
                    ["cmd", "/c", "start", "", action["name"]],
                    creationflags=0x08000000,
                    shell=False,
                )
                self._target_title = action["name"]
            elif kind == "focus":
                if not self._focus(action["title"]):
                    return f"failed: I could not find the '{action['title']}' window."
                self._target_title = action["title"]
            time.sleep(0.12)
            if self.stopped:
                return "stopped"
        return "done"

    def _focus(self, title: str) -> bool:
        try:
            import pygetwindow as gw

            windows = [w for w in gw.getAllWindows() if w.title and title.lower() in w.title.lower() and w.visible]
            if not windows:
                return False
            window = windows[0]
            if window.isMinimized:
                window.restore()
            window.activate()
            return True
        except Exception:
            return False

