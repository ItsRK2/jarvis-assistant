# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Small tray icon: shows the assistant is running. Right-click it and pick Quit to stop."""
import threading


def start(on_quit=None) -> bool:
    """Start a tray icon in the background. Returns False when pystray is not installed."""
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception:
        return False

    size = 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, size - 4, size - 4), fill=(15, 20, 27, 255), outline=(90, 200, 250, 255), width=4)
    draw.ellipse((22, 22, 42, 42), fill=(90, 200, 250, 255))

    def do_quit(icon, item):
        try:
            icon.stop()
        except Exception:
            pass
        if on_quit is not None:
            on_quit()

    try:
        icon = pystray.Icon(
            "jarvis",
            image,
            "Jarvis assistant",
            menu=pystray.Menu(pystray.MenuItem("Quit", do_quit)),
        )
        threading.Thread(target=icon.run, daemon=True).start()
        return True
    except Exception:
        return False
