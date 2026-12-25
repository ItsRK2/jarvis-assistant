# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Take a screenshot of the main screen and return it as JPEG base64 text."""
import base64
import io

import mss
from PIL import Image

import config


def grab_screen_ex():
    """Capture the primary monitor.

    Returns (base64 JPEG, size) where size is a dict with the real screen
    rectangle: left, top, width, height.
    """
    with mss.mss() as sct:
        index = config.SCREEN_MONITOR
        if index < 1 or index >= len(sct.monitors):
            index = 1  # main monitor
        monitor = sct.monitors[index]
        shot = sct.grab(monitor)
        image = Image.frombytes("RGB", shot.size, shot.rgb)

    size = {"left": monitor["left"], "top": monitor["top"], "width": shot.size[0], "height": shot.size[1]}

    if image.width > config.SCREEN_MAX_WIDTH:
        height = round(image.height * config.SCREEN_MAX_WIDTH / image.width)
        image = image.resize((config.SCREEN_MAX_WIDTH, height), Image.Resampling.LANCZOS)

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=config.SCREEN_JPEG_QUALITY)
    return base64.b64encode(buffer.getvalue()).decode("ascii"), size


def grab_screen() -> str:
    """Capture the primary monitor as a small JPEG, ready for the API."""
    return grab_screen_ex()[0]
