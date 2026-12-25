# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Global hotkey helpers: the stop key (stops speech and screen actions) and the push-to-talk key."""
import threading

import config

_stop = threading.Event()
_ptt = threading.Event()
_listener = None


def _ensure_listener() -> None:
    global _listener
    if _listener is not None:
        return
    from pynput import keyboard

    targets = {}
    if config.STOP_KEY and config.STOP_KEY != "off":
        targets[config.STOP_KEY.lower()] = _stop
    if config.PTT_KEY and config.PTT_KEY != "off":
        targets[config.PTT_KEY.lower()] = _ptt

    def on_press(key) -> None:
        name = getattr(key, "name", None) or getattr(key, "char", None)
        if not name:
            return
        event = targets.get(str(name).lower())
        if event is not None:
            event.set()

    _listener = keyboard.Listener(on_press=on_press)
    _listener.daemon = True
    _listener.start()


def stop_pressed() -> bool:
    _ensure_listener()
    return _stop.is_set()


def clear_stop() -> None:
    _stop.clear()


def ptt_pressed() -> bool:
    _ensure_listener()
    return _ptt.is_set()


def clear_ptt() -> None:
    _ptt.clear()
