# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Offline smoke test: checks the parts that need no internet, no microphone, and no real clicks.

Run:  .venv\\Scripts\\python smoke_test.py
"""
import io
import sys
import tempfile
import time
from pathlib import Path


def main() -> int:
    results = []

    def check(name, fn):
        try:
            fn()
            results.append((name, True, ""))
        except Exception as exc:
            results.append((name, False, f"{type(exc).__name__}: {exc}"))

    def imports():
        import assistant  # noqa: F401
        import brain  # noqa: F401
        import config  # noqa: F401
        import control  # noqa: F401
        import control_flow  # noqa: F401
        import keys  # noqa: F401
        import memory  # noqa: F401
        import overlay  # noqa: F401
        import screen  # noqa: F401
        import timers  # noqa: F401
        import tray  # noqa: F401
        import voice  # noqa: F401

    def timers_ok():
        import timers

        assert timers.parse("remind me in 5 minutes to check the oven") == (300, "check the oven", "I will remind you in 5 minutes.")
        assert timers.parse("set a timer for 30 seconds")[0] == 30
        assert timers.parse("5 minute timer")[0] == 300
        assert timers.parse("hello") is None
        assert timers.parse("remind me in 0 minutes") is None

    def memory_ok():
        import memory

        old_file = memory.FILE
        try:
            with tempfile.TemporaryDirectory() as tmp:
                memory.FILE = Path(tmp) / "memory.json"
                memory.add_fact("My name is Ricky")
                memory.add_fact("My name is Ricky")
                assert memory.facts() == ["My name is Ricky"]
                memory.set_style("detailed")
                assert memory.style() == "detailed"
                assert memory.save_routine("Work Setup", [{"action": "press", "key": "enter"}]) == "work setup"
                assert memory.get_routine("my work setup")["actions"][0]["key"] == "enter"
                export_path = str(Path(tmp) / "backup.json")
                assert memory.export_memory(export_path) == 1
                memory.clear_facts()
                got = memory.import_memory(export_path)
                assert got["facts"] == 1 and got["routines"] == 1
                memory.set_style("short")
        finally:
            memory.FILE = old_file

    def control_ok():
        import control

        assert control.is_yes("yes") and control.is_yes("yeah go ahead") and not control.is_yes("no")
        assert not control.is_yes(None) and not control.is_yes("maybe")
        cleaned = control.clean_actions(
            [
                {"action": "click", "x": 10, "y": 20},  # no text label: dropped
                {"action": "click", "text": "Save"},
                {"action": "press", "key": "volup"},
                {"action": "press", "key": "rm -rf"},
                {"action": "hotkey", "keys": ["ctrl", "c"]},
                {"action": "hotkey", "keys": ["shift", "delete"]},  # blocked
                {"action": "url", "url": "https://youtube.com"},
                {"action": "url", "url": "javascript:alert(1)"},  # dropped
                {"action": "launch", "name": "../evil.exe"},  # dropped
                {"action": "wait", "seconds": 99},
            ]
        )
        kinds = [a["action"] for a in cleaned]
        assert kinds == ["click", "press", "hotkey", "url", "wait"], kinds
        assert cleaned[-1]["seconds"] == 5.0
        assert control.is_risky([{"action": "type", "text": "delete everything"}])
        assert not control.is_risky([{"action": "type", "text": "hello"}])

    def keys_ok():
        import keys

        assert keys.stop_pressed() in (True, False)

    def screen_ok():
        import screen

        image_b64, size = screen.grab_screen_ex()
        assert len(image_b64) > 1000
        assert size["width"] > 0 and size["height"] > 0

    def prompt_ok():
        import brain

        prompt = brain._system_prompt()
        assert prompt.strip()
        assert len(brain.PLANNER_PROMPT) > 100

    def json_ok():
        import brain

        data = brain._read_json('text ```json {"reply": "Hi", "actions": []} ``` more')
        assert data == {"reply": "Hi", "actions": []}

    def overlay_ok():
        from overlay import Overlay

        box = Overlay()
        box.start()
        time.sleep(0.4)
        box.show("smoke test", "status", 0)
        time.sleep(0.4)
        box.hide()

    check("imports", imports)
    check("timers", timers_ok)
    check("memory + backup", memory_ok)
    check("control filters + risky + yes/no", control_ok)
    check("keys listener", keys_ok)
    check("screen capture", screen_ok)
    check("prompts", prompt_ok)
    check("plan JSON reader", json_ok)
    check("overlay", overlay_ok)

    failed = 0
    for name, ok, error in results:
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  -> " + error))
        if not ok:
            failed += 1
    print(f"\n{len(results) - failed}/{len(results)} passed.")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
