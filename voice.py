# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Ears and mouth: local wake word, local speech to text, and Windows speech output."""
import hashlib
import io
import os
import subprocess
import time

import numpy as np

import config
import keys

SAMPLE_RATE = 16000
BLOCK = 1280  # 80 ms of audio, the frame size the openWakeWord model expects
WAKE_THRESHOLD = 0.5
SPEECH_RMS = 250.0  # int16 loudness that counts as speech
SILENCE_SECONDS = 0.6  # stop recording after this much quiet
MAX_SECONDS = 12.0
START_TIMEOUT_SECONDS = 8.0  # time to start talking after the wake word

PORCUPINE_MODEL_URL = "https://rest.picovoice.ai/en/api/ppn"


def _openwakeword_phrase() -> str:
    return config.WAKE_WORD.replace("_", " ").replace("-", " ").title()


def wake_phrase() -> str:
    """Readable form of the wake word, e.g. 'Hey Rossi' or 'Hey Jarvis'."""
    if config.WAKE_ENGINE == "porcupine":
        return config.WAKE_PHRASE
    return _openwakeword_phrase()


def train_wake_model(phrase: str = None, platform: str = "windows") -> str:
    """Train a free Porcupine wake word model (.ppn) for the phrase and save it.

    Needs PICOVOICE_ACCESS_KEY in .env (free from https://console.picovoice.ai).
    Returns the path of the saved model file.
    """
    import requests

    phrase = (phrase or config.WAKE_PHRASE).strip()
    key = config.PICOVOICE_ACCESS_KEY
    if not key:
        raise RuntimeError(
            "PICOVOICE_ACCESS_KEY is empty. Get a free AccessKey at https://console.picovoice.ai "
            "and set it in .env."
        )
    try:
        response = requests.post(
            PORCUPINE_MODEL_URL,
            headers={"x-api-key": key},
            json={"platform": platform, "phrase": phrase},
            timeout=60,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"Cannot reach Picovoice. Check your internet connection. ({exc})") from exc
    if response.status_code == 403:
        raise RuntimeError("The Picovoice AccessKey is wrong. Copy it again from https://console.picovoice.ai .")
    if response.status_code == 400:
        raise RuntimeError(
            f"Picovoice did not accept the phrase '{phrase}'. Use 2 or more words, for example 'Hey Rossi'."
        )
    if response.status_code != 200:
        raise RuntimeError(f"Picovoice returned error {response.status_code}. Try again in a moment.")
    path = config.WAKE_MODEL_FILE
    path.write_bytes(response.content)
    return str(path)


class _PorcupineEngine:
    """Picovoice Porcupine: free local wake word engine for any phrase."""

    def __init__(self):
        if not config.PICOVOICE_ACCESS_KEY:
            raise RuntimeError(
                "No Picovoice AccessKey. Get a free key at https://console.picovoice.ai, "
                "set PICOVOICE_ACCESS_KEY in .env, then run: python assistant.py --wake-setup"
            )
        if not config.WAKE_MODEL_FILE.exists():
            raise RuntimeError(
                f"Wake word model file not found: {config.WAKE_MODEL_FILE.name}. "
                "Run: python assistant.py --wake-setup"
            )
        import pvporcupine

        self._p = pvporcupine.create(
            access_key=config.PICOVOICE_ACCESS_KEY,
            keyword_paths=[str(config.WAKE_MODEL_FILE)],
        )
        self.frame_len = self._p.frame_length

    def reset(self):
        pass

    def process(self, frame) -> bool:
        return self._p.process(frame) >= 0

    def close(self):
        self._p.delete()


class _OpenWakeWordEngine:
    """openWakeWord: free local wake word engine with built-in phrases only."""

    frame_len = BLOCK

    def __init__(self):
        import openwakeword
        from openwakeword.model import Model
        from openwakeword.utils import download_models

        models_dir = os.path.join(os.path.dirname(openwakeword.__file__), "resources", "models")
        have = os.listdir(models_dir) if os.path.isdir(models_dir) else []
        if not any(name.startswith(config.WAKE_WORD) and name.endswith(".onnx") for name in have):
            download_models()  # first run only: free models, about 10 MB
        self.model = Model(wakeword_models=[config.WAKE_WORD], inference_framework="onnx")

    def reset(self):
        self.model.reset()

    def process(self, frame) -> bool:
        scores = self.model.predict(frame.reshape(-1))
        return max(scores.values()) >= WAKE_THRESHOLD

    def close(self):
        pass


def _make_engine():
    if config.WAKE_ENGINE == "openwakeword":
        return _OpenWakeWordEngine()
    return _PorcupineEngine()


def _rms(frame) -> float:
    return float(np.sqrt(np.mean(frame.astype(np.float64) ** 2)))


def mic_levels(seconds: float = 5.0):
    """Record from the mic and return the loudness (RMS) of each 0.1 s block, plus the speech threshold."""
    import sounddevice as sd

    block = 1600  # 0.1 s at 16 kHz
    levels = []
    with sd.InputStream(
        samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=block, device=config.INPUT_DEVICE
    ) as stream:
        for _ in range(int(seconds / 0.1)):
            frame, _ = stream.read(block)
            levels.append(_rms(frame.reshape(-1)))
    return levels, SPEECH_RMS


class Ears:
    """Listens for the wake word and records one spoken question."""

    def __init__(self):
        import sounddevice as sd

        self.sd = sd
        self.engine = _make_engine()
        self._whisper = None

    def close(self):
        self.engine.close()

    def load_speech(self) -> None:
        """Load the speech-to-text model now, so the first question is fast."""
        self._load_whisper()

    def _load_whisper(self):
        if self._whisper is None:
            import logging

            logging.getLogger("huggingface_hub").setLevel(logging.ERROR)  # hide download notices
            from faster_whisper import WhisperModel

            self._whisper = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
        return self._whisper

    def wait_and_record(self, announce=None):
        """Block until the wake word, then record one question.

        Returns int16 audio, or None if no speech was heard.
        """
        block = self.engine.frame_len
        block_secs = block / SAMPLE_RATE
        with self.sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=block,
            device=config.INPUT_DEVICE,
        ) as stream:
            # Drop stale audio, then listen for the wake word.
            for _ in range(3):
                stream.read(block)
            self.engine.reset()
            keys.clear_ptt()
            while True:
                frame, _ = stream.read(block)
                if keys.ptt_pressed():
                    keys.clear_ptt()
                    break
                if self.engine.process(frame.reshape(-1)):
                    break
            keys.clear_ptt()

            if announce:
                announce()
            beep()  # one high beep = the mic is open and I am recording now
            for _ in range(2):
                stream.read(block)  # drop the sound of the beep

            # Record the question: wait for speech, then stop after a short silence.
            chunks = []
            spoke = False
            silence = 0.0
            elapsed = 0.0
            while elapsed < MAX_SECONDS:
                frame, _ = stream.read(block)
                elapsed += block_secs
                loud = _rms(frame) >= SPEECH_RMS
                if not spoke:
                    if loud:
                        spoke = True
                        chunks.append(frame.copy())
                    elif elapsed >= START_TIMEOUT_SECONDS:
                        return None
                else:
                    chunks.append(frame.copy())
                    silence = 0.0 if loud else silence + block_secs
                    if silence >= SILENCE_SECONDS:
                        break
            if not chunks:
                return None
            return np.concatenate(chunks, axis=0).reshape(-1)

    def listen_once(self, max_wait: float = 6.0, max_seconds: float = 6.0, silence: float = 0.8):
        """Record one short answer (for example 'yes') without the wake word.

        Returns int16 audio, or None if nobody spoke.
        """
        block = self.engine.frame_len
        block_secs = block / SAMPLE_RATE
        with self.sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=block,
            device=config.INPUT_DEVICE,
        ) as stream:
            for _ in range(3):
                stream.read(block)
            beep()  # one high beep = the mic is open and I am recording now
            for _ in range(2):
                stream.read(block)  # drop the sound of the beep
            chunks = []
            spoke = False
            quiet = 0.0
            elapsed = 0.0
            while elapsed < max_seconds:
                frame, _ = stream.read(block)
                elapsed += block_secs
                loud = _rms(frame) >= SPEECH_RMS
                if not spoke:
                    if loud:
                        spoke = True
                        chunks.append(frame.copy())
                    elif elapsed >= max_wait:
                        return None
                else:
                    chunks.append(frame.copy())
                    quiet = 0.0 if loud else quiet + block_secs
                    if quiet >= silence:
                        break
            if not chunks:
                return None
            return np.concatenate(chunks, axis=0).reshape(-1)

    def transcribe(self, audio: np.ndarray) -> str:
        """Turn int16 audio into text with a local Whisper model (free, offline)."""
        audio_f = audio.astype(np.float32) / 32768.0
        segments, _ = self._load_whisper().transcribe(
            audio_f, language="en", beam_size=1, condition_on_previous_text=False, without_timestamps=True
        )
        return " ".join(segment.text.strip() for segment in segments).strip()


# Windows built-in voice (System.Speech). No extra package or key needed.
_PS_SCRIPT = (
    "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$s.Rate = {rate}; $s.Volume = {volume}; "
    "$s.Speak([Console]::In.ReadToEnd())"
)


def beep(cancelled: bool = False) -> None:
    """Short beep: high = start talking, low = cancelled or stopped."""
    try:
        import winsound

        winsound.Beep(420 if cancelled else 880, 120)
    except Exception:
        pass


def _speak_edge(text: str, volume: int) -> None:
    """Natural voice through Microsoft Edge online voices (free, needs internet)."""
    import asyncio

    import edge_tts
    import sounddevice as sd
    import soundfile as sf

    rate = f"{max(-50, min(50, config.VOICE_RATE * 5)):+d}%"

    async def collect() -> bytes:
        talk = edge_tts.Communicate(text, config.TTS_VOICE, rate=rate)
        data = b""
        async for part in talk.stream():
            if part["type"] == "audio":
                data += part["data"]
        return data

    # Same line said before? Play the saved audio at once (no network wait).
    cache_dir = config.BASE_DIR / ".tts_cache"
    key = hashlib.sha1(f"{config.TTS_VOICE}|{rate}|{text}".encode("utf-8")).hexdigest()[:20]
    cache_file = cache_dir / f"{key}.mp3"
    data = None
    if cache_file.exists():
        try:
            data = cache_file.read_bytes()
        except OSError:
            data = None
    if not data:
        data = asyncio.run(collect())
        if not data:
            raise RuntimeError("No audio from the online voice.")
        try:
            cache_dir.mkdir(exist_ok=True)
            cache_file.write_bytes(data)
            saved = sorted(cache_dir.glob("*.mp3"), key=lambda path: path.stat().st_mtime)
            for old in saved[:-200]:
                old.unlink(missing_ok=True)
        except OSError:
            pass
    pcm, sample_rate = sf.read(io.BytesIO(data), dtype="float32")
    if volume <= 0:
        return  # silent test
    keys.clear_stop()
    sd.play(pcm * (volume / 100.0), sample_rate)
    while sd.get_stream().active:
        if keys.stop_pressed():
            sd.stop()
            break
        time.sleep(0.03)


def _speak_sapi(text: str, volume: int) -> None:
    """Say the text out loud with the Windows speech voice. volume=0 is a silent test."""
    rate = max(-10, min(10, config.VOICE_RATE))
    script = _PS_SCRIPT.format(rate=rate, volume=max(0, min(100, volume)))
    proc = subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=0x08000000,  # CREATE_NO_WINDOW
    )
    try:
        proc.stdin.write(text.encode("utf-8"))
        proc.stdin.close()
    except (OSError, ValueError):
        pass
    keys.clear_stop()
    while proc.poll() is None:
        if volume > 0 and keys.stop_pressed():
            proc.terminate()
            break
        time.sleep(0.03)


def speak(text: str, volume: int = 100) -> None:
    """Say the text out loud. Uses the natural online voice, or the Windows voice if offline."""
    if config.TTS_ENGINE == "edge":
        try:
            _speak_edge(text, volume)
            return
        except Exception:
            pass  # offline or voice service problem: use the Windows voice instead
    _speak_sapi(text, volume)
