# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Ask a free vision model a question about the screen, or for a short action plan.

Uses the free NVIDIA API first. If it fails (for example with NVIDIA's
"content safety screening" 503 outage), it tries the free backup service
(Groq by default) when BACKUP_API_KEY is set in .env.
"""
import json
import time

import requests

import config
import memory

SYSTEM_PROMPT = (
    "You are a helpful voice assistant. You can see the user's screen through a screenshot. "
    "Answer what the user asks about the screen. {style}"
    "Use plain text only. No markdown, no lists, no emoji. "
    "If the screenshot does not show the answer, say that you are not sure.{facts}"
)
STYLE_SHORT = "Keep the answer short: 1 to 3 spoken sentences. "
STYLE_DETAILED = "Give a clear answer in 2 to 5 short spoken sentences. "


def _facts_line() -> str:
    items = memory.facts()
    if not items:
        return ""
    return " Things to remember about the user: " + "; ".join(items) + "."


def _system_prompt() -> str:
    style = STYLE_DETAILED if memory.style() == "detailed" else STYLE_SHORT
    return SYSTEM_PROMPT.format(style=style, facts=_facts_line())

PLANNER_PROMPT = (
    "You are a voice assistant that can look at the user's screen and control the mouse and keyboard. "
    "Decide what the user wants. If it is only a question about the screen, do not act. "
    "If it needs screen actions, make the shortest plan that does the job in one go. "
    "Do not ask the user questions. Do not plan destructive actions (deleting files, buying, sending messages) "
    "unless the user clearly asked for that exact thing.\n"
    "You cannot guess screen coordinates, so never use coordinates. Use only these actions:\n"
    '- {"action": "launch", "name": "notepad"}  (opens a Windows app by its program name)\n'
    '- {"action": "focus", "title": "Notepad"}  (switches to an open window whose title contains this text)\n'
    '- {"action": "click", "text": "Save"}  (clicks the screen item with this exact visible text label)\n'
    '- {"action": "type", "text": "text to type into the focused window"}\n'
    '- {"action": "press", "key": "win|enter|tab|esc|backspace|delete|up|down|left|right|home|end|pageup|pagedown|space|volup|voldown|mute|playpause|nextsong|prevsong"}\n'
    '- {"action": "url", "url": "https://youtube.com"}  (opens a website in the default browser)\n'
    '- {"action": "hotkey", "keys": ["ctrl", "l"]}  (modifiers ctrl/alt/shift/win plus one key or letter)\n'
    '- {"action": "scroll", "amount": -5 to 5}  (positive scrolls up, negative down, at the mouse cursor)\n'
    '- {"action": "wait", "seconds": 0.1 to 5}\n'
    "How to plan well:\n"
    "- To open an app: launch it, wait 1 to 2 seconds, then type or use keys.\n"
    "- To search the web or open a site: launch the browser, wait 2 seconds, hotkey ctrl+l, type the address, press enter.\n"
    "- After a click or enter, add a short wait (1 second) before the next step.\n"
    "- Click only items whose label you can read on the screenshot. Prefer keys when they are simpler.\n"
    "- To copy or paste: hotkey ctrl+c or ctrl+v. To undo: hotkey ctrl+z.\n"
    "- For slow browser puzzle games (for example Wordle), read the screen, then click by text and type letters.\n"
    "- Use at most 10 actions.\n"
    "Answer with JSON only, no markdown, no extra text, in this exact shape:\n"
    '{"reply": "one short spoken sentence that says what you will do or answers the question", "actions": [ ... ]}\n'
    'If no action is needed, actions is []. If earlier actions are listed as already done, first check the screenshot: '
    'if the user\'s request is complete, return actions [] and put the short final answer in reply.'
)


class BrainError(Exception):
    """A problem the user can see and fix (key, rate limit, network, model name)."""


# Services that failed recently: name -> time (seconds) to try again. Saves the retry wait during outages.
_DOWN = {}


def _explain(status: int, body: str, model: str, base_url: str) -> str:
    text = body.lower()
    if status == 401:
        return "The API key is missing or wrong. Check the key in .env."
    if status == 403:
        return "This key cannot use this model. Try another free vision model in .env."
    if status in (404, 410):
        return (
            f"The model '{model}' is not available on the free API. "
            "Set a free vision model in .env (see .env.example)."
        )
    if status == 429:
        return "The free rate limit is reached. Wait a minute and try again."
    if status == 503 and "content safety" in text:
        return (
            "NVIDIA's image safety check is down right now. This is an NVIDIA server problem, not your key. "
            "Wait a few minutes and try again. Text-only questions still work."
        )
    if status >= 500:
        return "The vision API had a server problem. Try again in a moment."
    snippet = body.strip().replace("\n", " ")[:200]
    return f"The vision API returned error {status}: {snippet}"


def _complete(
    base_url: str, api_key: str, model: str, messages: list, extra: dict, timeout: int, server_retries: int = 2
) -> str:
    """Send one chat request and return the text answer. Retries server errors twice."""
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": 400,
        "temperature": 0.3,
        "top_p": 0.9,
        "stream": False,
    }
    payload.update(extra)

    response = None
    tries = 0
    drops = 0
    while tries < 2:
        tries += 1
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.RequestException as exc:
            raise BrainError(f"Cannot reach the vision API. Check your internet connection. ({exc})") from exc
        if response.status_code == 200:
            break
        # Some models reject the reasoning_effort field. Retry once without it.
        if response.status_code == 400 and "reasoning_effort" in payload:
            payload.pop("reasoning_effort", None)
            tries -= 1
            continue
        # Server errors (503 image safety check, 5xx) are often short. Retry with a pause.
        if response.status_code >= 500 and drops < server_retries:
            drops += 1
            time.sleep(3)
            tries -= 1
            continue
        raise BrainError(_explain(response.status_code, response.text, model, base_url))

    try:
        text = (response.json()["choices"][0]["message"].get("content") or "").strip()
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise BrainError("The vision API sent an unexpected reply.") from exc
    if not text:
        raise BrainError("The model sent an empty answer. Try again, or pick another model in .env.")
    return text


def _providers():
    """List of (name, base_url, key, model, extra_params) to try in order."""
    providers = []
    if config.NVIDIA_API_KEY:
        extra = {"reasoning_effort": config.REASONING_EFFORT} if config.REASONING_EFFORT else {}
        providers.append(("NVIDIA", config.NVIDIA_BASE_URL, config.NVIDIA_API_KEY, config.VISION_MODEL, extra))
    if config.BACKUP_API_KEY:
        providers.append(("backup", config.BACKUP_BASE_URL, config.BACKUP_API_KEY, config.BACKUP_MODEL, {}))
    for extra in getattr(config, "EXTRA_PROVIDERS", []):
        params = {} if extra["vision"] else {"text_only": True}
        if extra.get("reasoning"):
            params["reasoning_effort"] = extra["reasoning"]
        providers.append((extra["name"], extra["url"], extra["key"], extra["model"], params))
    return providers


def _strip_images(messages: list) -> list:
    """Text-only copy of the messages, for providers whose model cannot read pictures."""
    clean = []
    for message in messages:
        content = message.get("content")
        if isinstance(content, list):
            text = " ".join(part.get("text", "") for part in content if part.get("type") == "text").strip()
            clean.append({**message, "content": text})
        else:
            clean.append(message)
    return clean


def _ask_providers(messages: list, timeout: int, max_tokens: int = 400, fast: bool = False) -> str:
    providers = _providers()
    if not providers:
        raise BrainError("No API key is set. Add NVIDIA_API_KEY to .env (see .env.example).")
    if fast and len(providers) > 1:
        # Fast planning: try the backup (Groq) first, then extra providers, and keep NVIDIA last.
        providers = sorted(providers, key=lambda p: 0 if p[0] == "backup" else (2 if p[0] == "NVIDIA" else 1))

    now = time.time()
    alive = [p for p in providers if _DOWN.get(p[0], 0) <= now]
    ordered = alive + [p for p in providers if p not in alive]
    errors = []
    for index, (name, base_url, key, model, extra) in enumerate(ordered):
        last = index == len(ordered) - 1
        params = dict(extra)
        text_only = params.pop("text_only", False)
        send_messages = _strip_images(messages) if text_only else messages
        try:
            text = _complete(
                base_url,
                key,
                model,
                send_messages,
                {**params, "max_tokens": max_tokens},
                timeout,
                server_retries=2 if last else 0,
            )
            _DOWN.pop(name, None)
            return text
        except BrainError as exc:
            errors.append(f"{name}: {exc}")
            # Rate limits clear in about a minute; outages take longer.
            pause = 65 if "rate limit" in str(exc).lower() else config.PROVIDER_COOLDOWN
            _DOWN[name] = time.time() + pause
    if len(errors) == 1:
        raise BrainError(errors[0].split(": ", 1)[1])
    raise BrainError("All vision services failed. " + " | ".join(errors))


def _history_messages(history) -> list:
    messages = []
    for past_q, past_a in (history or []):
        messages.append({"role": "user", "content": past_q})
        messages.append({"role": "assistant", "content": past_a})
    return messages


def _image_question(question: str, image_b64: str) -> dict:
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": question},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
        ],
    }


def ask(question: str, image_b64: str, history=None, timeout: int = 90) -> str:
    """Send the question plus the screenshot and return the model's text answer."""
    messages = [{"role": "system", "content": _system_prompt()}]
    messages += _history_messages(history)
    messages.append(_image_question(question, image_b64))
    return _ask_providers(messages, timeout)


def _read_json(text: str) -> dict:
    """Find and read the JSON object in the model's answer (it may add code fences)."""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object")
    return json.loads(text[start : end + 1])


def plan(question: str, image_b64: str, history=None, done=None, timeout: int = 90) -> dict:
    """Ask the model for a short action plan. Returns {"reply": str, "actions": list}.

    done: list of action descriptions already run for this request (for the check round).
    """
    messages = [{"role": "system", "content": PLANNER_PROMPT + _facts_line()}]
    messages += _history_messages(history)
    request = "User request: " + question
    if done:
        request += "\nActions already done: " + ", then ".join(done) + "."
    messages.append(_image_question(request, image_b64))
    data = None
    for _attempt in range(2):
        text = _ask_providers(messages, timeout, max_tokens=1400, fast=bool(config.FAST_PLANNER))
        try:
            data = _read_json(text)
        except (ValueError, json.JSONDecodeError):
            data = None
            # Ask once more for a clean JSON answer (the last one may have been cut off).
            messages.append({"role": "assistant", "content": text[:2000]})
            messages.append(
                {
                    "role": "user",
                    "content": "That was not valid JSON or it was cut off. Send the same plan again as one complete, "
                    "valid JSON object only. Keep reply and text values short if needed.",
                }
            )
            continue
        break
    if not isinstance(data, dict):
        raise BrainError("The model sent a plan I could not read. Try asking again.")
    reply = str(data.get("reply") or "").strip()
    actions = data.get("actions")
    if not isinstance(actions, list):
        actions = []
    if not reply and not actions:
        raise BrainError("The model sent a plan I could not read. Try asking again.")
    return {"reply": reply or "I am not sure how to do that.", "actions": actions}
