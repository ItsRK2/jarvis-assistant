# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Read-only screen assistant: wake word -> screenshot -> answer by voice.

Usage:
    python assistant.py            # voice mode: say "Hey Jarvis", then ask about your screen
    python assistant.py --control  # voice mode with safe screen control (asks yes/no first, F12 stops)
    python assistant.py --ask "..."  # one typed question about the current screen
    python assistant.py --text     # typed questions, spoken answers, no microphone
    python assistant.py --check    # test key, screen, models, mic, and voice
    python assistant.py --wake-setup  # train the wake word model once (needs PICOVOICE_ACCESS_KEY)
"""
import argparse
import os
import sys

import config


def needs_key() -> bool:
    if config.NVIDIA_API_KEY or config.BACKUP_API_KEY:
        return False
    print("No API key found.")
    print("1. Get a free key at https://build.nvidia.com (sign in, then 'Get API Key').")
    print("2. Copy .env.example to .env and paste the key after NVIDIA_API_KEY=.")
    return True


def _overlay_show(overlay, text: str, kind: str = "status", seconds: float = 0) -> None:
    if overlay is not None:
        overlay.show(text, kind, seconds)


def answer(question: str, history: list, speak_answer: bool, overlay=None) -> bool:
    """Look at the screen, answer the question, and optionally say it out loud."""
    from brain import BrainError, ask
    from screen import grab_screen
    from voice import speak

    if overlay is not None:
        overlay.hide()  # keep the overlay out of the screenshot
    image_b64 = grab_screen()
    _overlay_show(overlay, "Looking at your screen...", "status")
    try:
        reply = ask(question, image_b64, history)
    except BrainError as exc:
        print(f"Error: {exc}")
        _overlay_show(overlay, f"Error: {exc}", "answer", seconds=10)
        if speak_answer:
            speak("Sorry, I could not get an answer. Read the message in the window.")
        return False

    print(f"Assistant: {reply}")
    _overlay_show(overlay, reply, "answer", seconds=15)
    if speak_answer:
        speak(reply)
    history.append((question, reply))
    del history[:-config.HISTORY_TURNS]
    return True


def control_turn(question: str, history: list, overlay, ears) -> None:
    """Control mode turn (see control_flow.control_turn)."""
    from control_flow import control_turn as _control_turn

    _control_turn(question, history, overlay, ears)


def run_wake_setup() -> int:
    from voice import train_wake_model

    print(f"Training wake word model for '{config.WAKE_PHRASE}' ...")
    try:
        path = train_wake_model()
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Saved {path}. Now run: python assistant.py")
    return 0


def run_mic_test() -> int:
    from voice import mic_levels

    print("Speak now for 5 seconds: say 'Hey Jarvis, what is on my screen' in your normal voice.")
    try:
        levels, threshold = mic_levels(5.0)
    except Exception as exc:
        print(f"FAILED: {exc}")
        return 1
    bar = "".join("#" if v >= threshold else "." for v in levels)
    print(f"Loudness: {bar}   (peak {max(levels):.0f}, speech needs {threshold:.0f})")
    if max(levels) < threshold:
        print("TOO QUIET. Raise the microphone level in Windows, pick another INPUT_DEVICE, or speak closer.")
    else:
        print("The microphone hears speech fine.")
    return 0


def run_voice(use_overlay: bool = True, control: bool = False) -> int:
    from voice import Ears, beep, speak, wake_phrase

    if needs_key():
        return 1
    config.CONTROL_MODE = bool(control)
    print(f"Loading wake word '{wake_phrase()}' ...")
    try:
        ears = Ears()
    except Exception as exc:
        print(f"Error: {exc}")
        return 1
    overlay = None
    if use_overlay and config.OVERLAY:
        from overlay import Overlay

        overlay = Overlay()
        overlay.start()
    try:
        from tray import start as start_tray

        start_tray(on_quit=lambda: os._exit(0))
    except Exception:
        pass
    history = []
    if config.CONTROL_MODE:
        print(
            f"Ready. Control mode: I click, type and scroll only after you say yes. "
            f"Press {config.STOP_KEY.upper()} to stop at any time."
        )
    else:
        print("Ready. Read-only mode: I look and answer, I do not click or type.")
    if config.PTT_KEY and config.PTT_KEY != "off":
        print(f"Say 'Hey Jarvis', or press {config.PTT_KEY.upper()} to talk.")
    print("Press Ctrl+C to quit.")
    if config.GREETING:
        print(f"Assistant: {config.GREETING}")
        speak(config.GREETING)
    while True:
        print()
        try:
            audio = ears.wait_and_record(
                announce=lambda: (
                    print("I'm listening... ask your question."),
                    print(f"Assistant: {config.LISTEN_REPLY}") if config.LISTEN_REPLY else None,
                    _overlay_show(overlay, "Listening... ask your question", "listen"),
                    beep(),
                    speak(config.LISTEN_REPLY) if config.LISTEN_REPLY else None,
                )
            )
        except KeyboardInterrupt:
            print("\nBye.")
            return 0
        if audio is None:
            print("I did not hear a question. Try again.")
            _overlay_show(overlay, "I did not hear a question. Try again.", "status", seconds=3)
            continue
        _overlay_show(overlay, "Hearing...", "status")
        question = ears.transcribe(audio)
        if not question:
            print("I could not understand the speech. Try again.")
            _overlay_show(overlay, "I could not understand the speech. Try again.", "status", seconds=3)
            continue
        print(f"You: {question}")
        from control_flow import handle_quick

        if handle_quick(question, overlay):
            continue
        if config.CONTROL_MODE:
            control_turn(question, history, overlay, ears)
        else:
            answer(question, history, speak_answer=True, overlay=overlay)


def run_text() -> int:
    from voice import speak

    if needs_key():
        return 1
    print("Typed mode: type a question about your screen. 'exit' or Ctrl+C to quit.")
    history = []
    try:
        while True:
            question = input("\nYou: ").strip()
            if not question:
                continue
            if question.lower() in ("exit", "quit"):
                return 0
            from control_flow import handle_quick

            if handle_quick(question, None):
                continue
            answer(question, history, speak_answer=True)
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")
        return 0


def run_check() -> int:
    from voice import wake_phrase

    if needs_key():
        return 1
    ok = True

    print(f"[1/5] Screen + NVIDIA model ({config.VISION_MODEL}) ...")
    try:
        from brain import ask
        from screen import grab_screen

        reply = ask("In one short sentence, say what is on this screen.", grab_screen(), None)
        print(f"      OK. Model said: {reply[:120]}")
    except Exception as exc:
        ok = False
        print(f"      FAILED: {exc}")

    ears = None
    print(f"[2/5] Wake word model ({wake_phrase()}) ...")
    try:
        from voice import Ears

        ears = Ears()
        print("      OK.")
    except Exception as exc:
        ok = False
        print(f"      FAILED: {exc}")

    if ears is not None:
        print(f"[3/5] Speech to text (Whisper '{config.WHISPER_MODEL}', downloads once) ...")
        try:
            import numpy as np

            ears.transcribe(np.zeros(16000, dtype=np.int16))
            print("      OK.")
        except Exception as exc:
            ok = False
            print(f"      FAILED: {exc}")

    print("[4/5] Microphone ...")
    try:
        import sounddevice as sd

        info = sd.query_devices(kind="input")
        with sd.InputStream(
            samplerate=16000, channels=1, dtype="int16", blocksize=1280, device=config.INPUT_DEVICE
        ) as stream:
            frame, _ = stream.read(1280)
        print(f"      OK. Input device: {info['name']}")
        print("      If the wake word misses, set INPUT_DEVICE in .env to another input number.")
    except Exception as exc:
        ok = False
        print(f"      FAILED: {exc}")

    print("[5/5] Voice output (silent test) ...")
    try:
        from voice import speak

        speak("Check complete.", volume=0)
        print("      OK.")
    except Exception as exc:
        ok = False
        print(f"      FAILED: {exc}")

    print("\nAll checks passed." if ok else "\nSome checks failed. Read the messages above.")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only screen assistant (see the screen, answer by voice).")
    parser.add_argument("--ask", metavar="QUESTION", help="ask one typed question about the current screen")
    parser.add_argument("--text", action="store_true", help="ask typed questions in a loop, answers are spoken")
    parser.add_argument("--check", action="store_true", help="test the key, screen, models, mic, and voice")
    parser.add_argument("--control", action="store_true", help="let the assistant click, type and scroll after you say yes")
    parser.add_argument("--wake-setup", action="store_true", help="train the wake word model once (needs PICOVOICE_ACCESS_KEY)")
    parser.add_argument("--mic-test", action="store_true", help="show how loud your voice is on the microphone")
    parser.add_argument("--no-overlay", action="store_true", help="voice mode without the status box")
    parser.add_argument("--game", action="store_true", help="control mode for slow puzzle games: many small rounds, one yes")
    parser.add_argument("--export-memory", metavar="FILE", help="save facts and routines to a JSON file")
    parser.add_argument("--import-memory", metavar="FILE", help="load facts and routines from a JSON file")
    parser.add_argument("--no-speak", action="store_true", help="with --ask: print the answer, do not say it")
    args = parser.parse_args()

    try:
        from owner import check_copy

        _state, _changed = check_copy()
        if _state == "modified":
            print("Notice: this copy of Jarvis was changed. It is not the official copy.")
            print("Only ItsRK2 may change Jarvis. See LICENSE.")
    except Exception:
        pass

    if args.export_memory:
        from memory import export_memory

        try:
            count = export_memory(args.export_memory)
        except OSError as exc:
            print(f"Error: {exc}")
            return 1
        print(f"Saved memory to {args.export_memory} ({count} routines).")
        return 0
    if args.import_memory:
        from memory import import_memory

        try:
            got = import_memory(args.import_memory)
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}")
            return 1
        print(f"Loaded memory: {got['facts']} facts, {got['routines']} routines.")
        return 0
    if args.game:
        config.GAME_MODE = True

    if args.mic_test:
        return run_mic_test()
    if args.wake_setup:
        return run_wake_setup()
    if args.check:
        return run_check()
    if args.ask:
        if needs_key():
            return 1
        return 0 if answer(args.ask, [], speak_answer=not args.no_speak) else 1
    if args.text:
        return run_text()
    return run_voice(use_overlay=not args.no_overlay, control=args.control or args.game)


if __name__ == "__main__":
    sys.exit(main())
