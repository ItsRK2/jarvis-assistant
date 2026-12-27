# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Voice control conversations: quick intents (memory, style, timers), saved routines, undo, and control rounds."""
import re

import config
import memory
import timers

_LAST_PLAN = {"actions": [], "question": ""}

_MODE_TARGETS = {
    "control": "control",
    "game": "game",
    "read only": "readonly",
    "readonly": "readonly",
    "read-only": "readonly",
    "voice only": "readonly",
    "safe": "readonly",
}


def current_mode_name() -> str:
    """Name of the mode that is on now: 'game', 'control' or 'read-only'."""
    if config.GAME_MODE:
        return "game"
    return "control" if config.CONTROL_MODE else "read-only"


def _mode_words(low: str):
    """Read 'activate control mode' style phrases. Returns (on, target) or None."""
    match = re.match(
        r"^(?:please )?(activate|enable|turn on|start|switch to|switch on|go to|enter) (.+)$", low
    )
    if match:
        on = True
    else:
        match = re.match(
            r"^(?:please )?(deactivate|disable|turn off|stop|leave|exit|switch off) (.+)$", low
        )
        if not match:
            return None
        on = False
    target = match.group(2).strip()
    if target.endswith(" mode"):
        target = target[: -len(" mode")].strip()
    target = _MODE_TARGETS.get(target)
    if not target:
        return None
    return on, target


def quick_reply(text: str, overlay=None) -> None:
    """Print and say a short answer, and show it in the overlay."""
    from voice import speak

    print(f"Assistant: {text}")
    if overlay is not None:
        overlay.show(text, "answer", 15)
    speak(text)


def fire_reminder(message: str, overlay=None) -> None:
    text = f"Reminder: {message}" if message else "Time is up."
    print()
    quick_reply(text, overlay)


def handle_quick(question: str, overlay=None) -> bool:
    """Handle small requests without the model: timers, answer style, memory. Returns True when handled."""
    q = " ".join((question or "").strip().split())
    low = q.lower().rstrip(" .!?")
    if not low:
        return False

    # Timers and reminders
    parsed = timers.parse(q)
    if parsed:
        seconds, message, reply = parsed
        timers.schedule(seconds, message, lambda msg: fire_reminder(msg, overlay))
        quick_reply(reply, overlay)
        return True

    # Answer style
    if re.search(r"\b(detailed|long|full)\b.*\banswers?\b", low) and re.search(r"\b(use|give|want|switch|be|more)\b", low):
        memory.set_style("detailed")
        quick_reply("Okay, I will give detailed answers.", overlay)
        return True
    if re.search(r"\b(short|brief)\b.*\banswers?\b", low) and re.search(r"\b(use|give|want|switch|be|more)\b", low):
        memory.set_style("short")
        quick_reply("Okay, I will give short answers.", overlay)
        return True

    # Modes: control, game, read-only
    if re.search(r"\b(what|which) mode\b", low):
        quick_reply(f"I am in {current_mode_name()} mode.", overlay)
        return True
    change = _mode_words(low)
    if change:
        on, target = change
        if target == "control":
            config.CONTROL_MODE = on
            if not on:
                config.GAME_MODE = False
            reply = (
                "Okay, control mode is on. I will ask before I click or type."
                if on
                else "Okay, control mode is off. I am in read-only mode now."
            )
        elif target == "game":
            if on:
                config.GAME_MODE = True
                config.CONTROL_MODE = True
                reply = "Okay, game mode is on. I will ask once, then keep playing."
            else:
                config.GAME_MODE = False
                reply = (
                    "Okay, game mode is off. Control mode is still on."
                    if config.CONTROL_MODE
                    else "Okay, game mode is off. I am in read-only mode."
                )
        else:
            config.CONTROL_MODE = not on
            config.GAME_MODE = False
            reply = (
                "Okay, read-only mode is on. I will only look and answer."
                if on
                else "Okay, read-only mode is off. Control mode is on."
            )
        quick_reply(reply, overlay)
        return True

    if re.match(r"^(?:remember|save) (?:this|that|it) as\b", low):
        return False  # saved routines are handled in control mode

    # Memory
    match = re.match(r"^(?:please )?(?:remember|note)(?: that)? (.{3,200})$", q, re.I)
    if match:
        memory.add_fact(match.group(1))
        quick_reply("Okay, I will remember that.", overlay)
        return True
    match = re.match(r"^(?:please )?call me ([A-Za-z][\w'\- ]{0,30})$", q, re.I)
    if match:
        name = match.group(1).strip()
        memory.add_fact(f"Call the user '{name}'")
        quick_reply(f"Okay, {name}.", overlay)
        return True
    if low in ("forget everything", "forget all facts", "clear your memory", "forget what you know about me"):
        memory.clear_facts()
        quick_reply("Okay, I forgot what I knew about you.", overlay)
        return True
    if low in ("what do you remember", "what do you remember about me"):
        facts = memory.facts()
        text = ("I remember: " + "; ".join(facts) + ".") if facts else "I do not remember anything about you yet."
        quick_reply(text, overlay)
        return True
    return False


def _plan_text(actions) -> str:
    from control import describe

    return ", then ".join(describe(action) for action in actions)


_APP_ALIASES = {
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "command prompt": "cmd",
    "cmd": "cmd",
    "powershell": "powershell",
    "file explorer": "explorer",
    "explorer": "explorer",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "firefox": "firefox",
    "spotify": "spotify",
    "settings": "ms-settings:",
    "task manager": "taskmgr",
    "snipping tool": "snippingtool",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "vs code": "code",
    "visual studio code": "code",
    "wordpad": "write",
}

_SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "reddit": "https://www.reddit.com",
    "netflix": "https://www.netflix.com",
    "twitter": "https://x.com",
    "amazon": "https://www.amazon.com",
    "spotify": "https://open.spotify.com",
    "wikipedia": "https://www.wikipedia.org",
    "wordle": "https://www.nytimes.com/games/wordle/index.html",
    "whatsapp": "https://web.whatsapp.com",
    "maps": "https://maps.google.com",
}


def _quick_control_plan(q: str):
    """Simple control commands made here at once, without a model call. Returns (actions, reply) or None."""
    from urllib.parse import quote_plus

    low = q.lower().strip().rstrip(" .!?")
    match = re.match(r"^(?:open|launch|start|go to|visit) (.+)$", low)
    if match:
        target = re.sub(r"^(?:the |my )", "", match.group(1).strip())
        target = re.sub(r" (?:app|website|site|page)$", "", target).strip()
        if " and " in target or " then " in target:
            return None
        if target in _SITES:
            return [{"action": "url", "url": _SITES[target]}], f"Opening {target}."
        if target in _APP_ALIASES:
            return [{"action": "launch", "name": _APP_ALIASES[target]}], f"Opening {target}."
        if re.fullmatch(r"[a-z0-9][a-z0-9\-]{1,40}\.[a-z]{2,10}(/\S{0,60})?", target):
            return [{"action": "url", "url": target}], f"Opening {target}."
        return None
    match = re.match(r"^(?:press|hit) (.+)$", low)
    if match:
        parts = match.group(1).replace("+", " ").split()
        if 1 <= len(parts) <= 4 and all(re.fullmatch(r"[a-z0-9]+", part) for part in parts):
            if len(parts) == 1:
                return [{"action": "press", "key": parts[0]}], f"Pressing {parts[0]}."
            return [{"action": "hotkey", "keys": parts}], "Pressing " + "+".join(parts) + "."
        return None
    match = re.match(r"^scroll (up|down)(?: (\d+))?$", low)
    if match:
        steps = min(5, max(1, int(match.group(2) or 1)))
        amount = steps if match.group(1) == "up" else -steps
        return [{"action": "scroll", "amount": amount}], f"Scrolling {match.group(1)}."
    match = re.match(r"^(?:search|google|look up) (?:the web )?(?:for )?(.+)$", q.strip(), re.I)
    if match:
        term = match.group(1).strip().rstrip(" .!?")
        if term and " and " not in term.lower():
            url = "https://www.google.com/search?q=" + quote_plus(term)
            return [{"action": "url", "url": url}], f"Searching for {term}."
        return None
    match = re.match(r"^(?:type|write) (.+)$", q.strip(), re.I)
    if match:
        text = match.group(1)[:500].strip()
        if text:
            return [{"action": "type", "text": text}], "Typing that now."
    return None


def _ask_yes(ears, overlay) -> bool:
    from control import is_yes

    if overlay is not None:
        overlay.show("Listening for yes or no...", "listen", 0)
    answer_text = None
    audio = ears.listen_once(max_wait=8.0)
    if audio is not None:
        answer_text = ears.transcribe(audio)
    if answer_text:
        print(f"You: {answer_text}")
    return is_yes(answer_text)


def _run_actions(actions, overlay) -> str:
    from control import Controller, describe

    controller = Controller()

    def on_step(index, action):
        text = f"Step {index + 1}/{len(actions)}: {describe(action)}\nPress {config.STOP_KEY.upper()} to stop."
        if overlay is not None:
            overlay.show(text, "status", 0)
        print("Doing: " + describe(action))

    def hide_overlay():
        if overlay is not None:
            overlay.hide()

    try:
        outcome = controller.run(actions, on_step=on_step, hide_overlay=hide_overlay)
    finally:
        controller.close()
    if outcome == "done":
        from control import typed_text_missing

        try:
            if typed_text_missing(actions):
                note = "I typed the text, but I cannot see it on the screen."
                print(note)
                if overlay is not None:
                    overlay.show(note, "status", 4)
        except Exception:
            pass
    return outcome


def _confirm_and_run(actions, reply, overlay, ears) -> str:
    """Speak the plan, ask for a clear yes, then run it. Returns 'ok', 'cancelled', 'stopped' or 'failed: ...'."""
    from voice import speak

    question_text = f"{reply} Say yes to run, or no to cancel."
    print(f"Assistant: {question_text}")
    if overlay is not None:
        overlay.show(f"{reply}\nSay yes to run, or no to cancel.", "answer", 0)
    speak(question_text)
    if not _ask_yes(ears, overlay):
        print("Cancelled. I did not touch the screen.")
        if overlay is not None:
            overlay.show("Cancelled. I did not touch the screen.", "status", 4)
        speak("Cancelled.")
        return "cancelled"
    return _run_actions(actions, overlay)


def _final_look(question, done, history, overlay) -> None:
    """Look at the screen one last time and say what is there now."""
    from brain import BrainError, ask
    from screen import grab_screen_ex
    from voice import speak

    if overlay is not None:
        overlay.hide()
        overlay.show("Checking the screen...", "status", 0)
    try:
        follow = ask(
            f"The user asked: {question}. I ran these actions: {_plan_text(done)}. "
            "In one short sentence, say what is on the screen now.",
            grab_screen_ex()[0],
            history,
        )
    except BrainError as exc:
        print(f"Error: {exc}")
        follow = "Done."
    quick_reply(follow, overlay)
    history.append((question, follow))
    del history[:-config.HISTORY_TURNS]


def control_turn(question: str, history: list, overlay, ears) -> None:
    """Control mode turn: saved routines, undo, or plan -> yes/no -> run (auto-continue after the first yes)."""
    from brain import BrainError, plan
    from screen import grab_screen_ex
    from voice import speak

    q = " ".join(question.strip().split())
    low = q.lower().rstrip(" .!?")

    # Save a routine: "save this as work setup"
    match = re.match(r"^(?:save|remember) (?:this|that|it) as (?:my |a )?(.+)$", q, re.I)
    if match:
        if not _LAST_PLAN["actions"]:
            quick_reply("There is nothing to save yet. Ask me to do something first.", overlay)
            return
        name = memory.save_routine(match.group(1), _LAST_PLAN["actions"], _LAST_PLAN["question"])
        quick_reply(f"Saved the routine '{name}'.", overlay)
        return

    if low in ("what routines do you have", "list routines", "list my routines"):
        names = list(memory.routines().keys())
        text = ("Your routines are: " + ", ".join(names) + ".") if names else "You have no saved routines yet."
        quick_reply(text, overlay)
        return

    # Undo, or run a saved routine: no model planning needed.
    actions = None
    reply = ""
    if low in ("undo", "undo that", "undo it", "undo the last thing"):
        actions = [{"action": "hotkey", "mods": ["ctrl"], "key": "z"}]
        reply = "I will undo the last action."
    else:
        match = re.match(r"^(?:run|do|start|use) (?:my )?(?:routine )?(.+)$", q, re.I)
        if match:
            routine = memory.get_routine(match.group(1))
            if routine:
                actions = clean_routine_actions(routine.get("actions") or [])
                reply = f"I will run your routine '{match.group(1).strip()}'."
    if actions is None:
        shortcut = _quick_control_plan(q)
        if shortcut:
            actions, reply = shortcut
            actions = clean_routine_actions(actions)
            if not actions:
                actions = None
        if actions:
            from control import is_risky

            if is_risky(actions):
                print("Note: this plan has a risky step (delete, buy, password...). I will ask you again.")
                reply = "This plan has a risky step. " + reply
    if actions:
        print(f"Plan: {_plan_text(actions)}")
        outcome = _confirm_and_run(actions, reply, overlay, ears)
        if outcome == "ok":
            _LAST_PLAN["actions"] = actions
            _LAST_PLAN["question"] = question
            _final_look(question, actions, history, overlay)
        elif outcome == "stopped":
            print("Stopped by you.")
            quick_reply("Stopped.", overlay)
        elif outcome.startswith("failed:"):
            quick_reply(outcome.split(":", 1)[1].strip(), overlay)
        return

    from control import is_risky
    import keys

    delivered = []
    rounds = max(1, config.GAME_ROUNDS if config.GAME_MODE else config.MAX_ROUNDS)
    for round_no in range(rounds):
        if keys.stop_pressed():
            keys.clear_stop()
            print("Stopped by you.")
            quick_reply("Stopped.", overlay)
            return
        if overlay is not None:
            overlay.hide()  # keep the overlay out of the screenshot
        image_b64, _ = grab_screen_ex()
        if overlay is not None:
            overlay.show("Thinking about what to do...", "status", 0)
        try:
            result = plan(question, image_b64, history, done=_plan_text(delivered) if delivered else None)
        except BrainError as exc:
            print(f"Error: {exc}")
            if overlay is not None:
                overlay.show(f"Error: {exc}", "answer", 10)
            speak("Sorry, I could not make a plan. Read the message in the window.")
            return

        actions = clean_routine_actions(result["actions"])
        reply = result["reply"]
        if not actions:
            # Done, or it was only a question.
            quick_reply(reply, overlay)
            history.append((question, reply))
            del history[:-config.HISTORY_TURNS]
            return

        print(f"Plan: {_plan_text(actions)}")
        risky = is_risky(actions)
        if risky:
            print("Note: this plan has a risky step (delete, buy, password...). I will ask you again.")
            reply = "This plan has a risky step. " + reply
        if round_no == 0 or not config.AUTO_CONTINUE or risky:
            outcome = _confirm_and_run(actions, reply, overlay, ears)
        else:
            print(f"Assistant: {reply}")
            if overlay is not None:
                overlay.show(reply, "answer", 0)
            speak(reply)
            outcome = _run_actions(actions, overlay)
        if outcome == "cancelled":
            return
        if outcome == "stopped":
            print("Stopped by you.")
            quick_reply("Stopped.", overlay)
            return
        if outcome.startswith("failed:"):
            quick_reply(outcome.split(":", 1)[1].strip(), overlay)
            return
        delivered.extend(actions)
        _LAST_PLAN["actions"] = actions
        _LAST_PLAN["question"] = question

    _final_look(question, delivered, history, overlay)


def clean_routine_actions(raw) -> list:
    from control import clean_actions

    return clean_actions(raw)
