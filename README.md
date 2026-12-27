# Jarvis — a free Windows voice assistant for your screen

Jarvis is a small voice assistant for Windows. Say "Hey Jarvis", ask a question about
your screen, and it answers out loud. With control mode, it can also click, type, scroll
and open apps or websites. It asks "yes or no" before it does anything, and the F12 key
stops it at once.

It uses free services only: a free NVIDIA vision key, free local speech models, and free
online voices. You need no paid account.

## What you need

- Windows 10 or 11 with a working microphone and speakers.
- Python 3.10 or newer (from https://python.org, tick "Add python.exe to PATH").
- A free NVIDIA API key: https://build.nvidia.com (sign in, then press "Get API Key").
- Internet. The screen picture goes to the AI service, and the voice is made online.
- About 700 MB of disk space for the free models (downloaded one time).

## Install (5 steps)

1. Unzip this folder, or clone the repo.
2. Double-click **`install_jarvis.bat`**.
   A small window opens. Read the license notice, tick the box to say you will not
   edit the files, and press **Continue**. Then paste your free NVIDIA key and press
   **Install Jarvis**.
   You can also add a backup key and tick "Start Jarvis when Windows starts".
3. Wait 2 to 5 minutes. The window makes `.venv`, installs the packages, writes `.env`,
   and downloads the free models.
4. Press **Start Jarvis** when it says "Jarvis is ready!".

That is all. The window does the same work as the terminal version (`python setup.py`).

If the window does not open, check that Python is installed and on PATH. Then run
`python installer.py` in a terminal to see the error.

## Use

- Say **"Hey Jarvis"**, wait for the beep, then ask your question.
- Press **F9** to talk without the wake word (push-to-talk).
- Press **F12** to stop the voice or the screen actions at once.
- Say **"stop"** or "no" when it asks for a yes or no.
- When Jarvis is ready it says **"Greetings sir, all systems online."** A high beep
  means the microphone is open and recording: after the wake word, and before it listens
  for your "yes" or "no". Speak after the beep.

### Change mode by voice

Say one of these at any time:

- **"Activate game mode"** (or "turn on game mode") — control mode for puzzle games.
- **"Activate control mode"** — safe screen control: it asks before it clicks or types.
- **"Activate read-only mode"** — it only looks and answers.
- **"Deactivate game mode"**, **"deactivate control mode"**, **"deactivate read-only mode"**.
- **"What mode are you in?"** — it says the mode that is on now.

The mode is not saved. After a restart it starts in the mode you used to start it
(`run.bat`, `run.bat --control` or `run.bat --game`).

### Control mode

Start it with `run.bat --control` (or `run.bat --game` for slow puzzle games: more small
rounds after one "yes").

- Jarvis shows the plan and asks "yes or no". Say "yes" to run it.
- `AUTO_CONTINUE=1` means later rounds run without asking again.
- Plans with risky words (delete, buy, pay, password, ...) always ask again.
- Shift+Delete is blocked.
- It can undo the last text with "undo", and it writes a log to `actions.log`.
- Simple commands skip the model and run at once (still after your "yes"): "open notepad",
  "open youtube", "open example.com", "search for cats", "type hello", "press enter",
  "press ctrl+c", "scroll down 2".
- Common lines are saved in `.tts_cache`, so Jarvis speaks them again without a network wait.

## Other commands

| Command | What it does |
| --- | --- |
| `run.bat` | Voice mode: ask about your screen |
| `run.bat --control` | Voice mode with safe screen control |
| `run.bat --game` | Control mode for puzzle games |
| `.venv\Scripts\python assistant.py --ask "..."` | One typed question about the screen |
| `.venv\Scripts\python assistant.py --text` | Typed questions, spoken answers |
| `.venv\Scripts\python assistant.py --mic-test` | Show how loud your voice is |
| `.venv\Scripts\python assistant.py --export-memory my.json` | Save facts and routines |
| `.venv\Scripts\python assistant.py --import-memory my.json` | Load facts and routines |
| `.venv\Scripts\python smoke_test.py` | Offline check of the main parts |
| `python setup.py` / `python installer.py` | Install again (terminal / window) |
| `python setup.py --startup` | Start Jarvis when Windows starts |

## Settings in `.env`

`.env.example` lists every setting with comments. The most used ones:

- `NVIDIA_API_KEY` — your free NVIDIA key (needed).
- `BACKUP_API_KEY` — optional free Groq key (https://console.groq.com/keys). Used when
  NVIDIA fails.
- `EXTRA_1_KEY`, `EXTRA_1_URL`, `EXTRA_1_MODEL` — optional extra free providers (any
  OpenAI-compatible API). Add `EXTRA_n_VISION=0` if the model cannot read pictures.
  Add `EXTRA_n_REASONING=none` to turn off slow "thinking" on models that support it
  (example: Inferway, `https://api.inferway.ai/v1`, `qwen/qwen4-35b-a3b-uncensored`).
- `FAST_PLANNER=1` — plan with the fast Groq model first.
- `WAKE_WORD` — `hey_jarvis` by default. Others: `alexa`, `hey_mycroft`, `hey_rhasspy`.
- `TTS_VOICE` — `en-GB-OliverNeural` by default. Also try `en-US-AndrewNeural`.
- `STOP_KEY=f12`, `PTT_KEY=f9` — the stop key and push-to-talk key.
- `ANSWER_STYLE` — `short` or `detailed`.
- `GREETING` — the line it says on start. The default is "Greetings sir, all systems online."

## Files

- `assistant.py` — start here. Voice loop, commands, checks.
- `brain.py` — talks to the AI services (NVIDIA first, then backups).
- `control.py`, `control_flow.py` — screen control: clean, confirm, run, verify.
- `voice.py`, `keys.py` — wake word, speech to text, speech, keys.
- `screen.py`, `overlay.py`, `tray.py` — screenshot, status box, tray icon.
- `memory.py`, `timers.py` — facts, style, routines, timers.
- `config.py` — reads `.env`.
- `installer.py`, `install_jarvis.bat` — the setup window most people use.
- `setup.py`, `smoke_test.py`, `make_zip.py` — terminal install, offline test, build a zip.
- `owner.py` — owner password and edit shield (see Owner tools).

## Privacy

- Your keys stay in `.env` on your PC. Do not share `.env`.
- The screen picture and your question go to the AI service you configured.
- The microphone audio is turned into text on your PC (Whisper).
- `memory.json` and `actions.log` stay on your PC.

## License

Copyright (c) 2026 ItsRK2. All rights reserved.

The code is public so people can read it, but this is not an open-source license.
You may run Jarvis and share the official link or zip. You may not change it or
publish a changed copy. See `LICENSE`.

### Owner tools (ItsRK2 only)

Jarvis has a light edit shield in `owner.py`. Every code file gets a fingerprint,
sealed with the owner password.

| Command | What it does |
| --- | --- |
| `python owner.py setup` | First time: choose the owner password (typed hidden), then seal every file |
| `python owner.py seal` | After you change files: seal again (asks the password) |
| `python owner.py check` | Show if this copy is the sealed official one |

`owner_lock.json` and `owner_seal.json` hold only a salted password hash and file
fingerprints, so they are safe to commit and share. When a copy does not match the
seal, Jarvis prints on start: "this copy of Jarvis was changed. It is not the
official copy."

Limit: the code is public text. A person can still edit a copy and delete the
check. The license is what gives the owner the right; the check only warns users.
