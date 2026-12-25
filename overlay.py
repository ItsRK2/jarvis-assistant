# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Small always-on-top box that shows what the assistant is doing."""
import queue
import threading

BG = "#0f141b"
EDGE = "#2c3745"
FG = "#eef3f9"
ACCENT = "#5ac8fa"


class Overlay(threading.Thread):
    """Draws a dark status box at the top center of the screen.

    Call show(text, kind, seconds) from any thread. kind is "listen",
    "status" or "answer". seconds > 0 hides the box after that time.
    If the screen is not available, the overlay does nothing.
    """

    def __init__(self):
        super().__init__(daemon=True, name="overlay")
        self._q = queue.Queue()

    def show(self, text: str, kind: str = "status", seconds: float = 0) -> None:
        self._q.put((text, kind, seconds))

    def hide(self) -> None:
        self._q.put(("", "hide", 0))

    def run(self) -> None:
        try:
            import tkinter as tk

            self.root = tk.Tk()
        except Exception:
            return  # no screen: the assistant works without the overlay
        self.tk = tk
        root = self.root
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.93)
        root.configure(bg=BG)
        self.frame = tk.Frame(root, bg=BG, padx=20, pady=12, highlightbackground=EDGE, highlightthickness=1)
        self.frame.pack()
        self.status_font = ("Segoe UI", 13)
        self.answer_font = ("Segoe UI", 16)
        self.label = tk.Label(
            self.frame, text="", fg=FG, bg=BG, font=self.status_font, wraplength=640, justify="left"
        )
        self.label.pack()
        self._hide_id = None
        root.withdraw()
        root.after(40, self._poll)
        root.mainloop()

    def _place(self) -> None:
        root = self.root
        root.update_idletasks()
        w = max(160, root.winfo_reqwidth())
        h = max(40, root.winfo_reqheight())
        # Always fixed at the top center of the screen.
        x = (root.winfo_screenwidth() - w) // 2
        y = 8
        root.geometry(f"{w}x{h}+{x}+{y}")

    def _poll(self) -> None:
        try:
            changed = False
            while True:
                text, kind, seconds = self._q.get_nowait()
                changed = True
                if kind == "hide" or not text:
                    self.root.withdraw()
                    continue
                if kind == "answer":
                    self.label.configure(text=text, font=self.answer_font, fg=FG)
                elif kind == "listen":
                    self.label.configure(text="● " + text, font=self.status_font, fg=ACCENT)
                else:
                    self.label.configure(text=text, font=self.status_font, fg="#b8c4d4")
                self._place()
                self.root.deiconify()
                if self._hide_id is not None:
                    self.root.after_cancel(self._hide_id)
                    self._hide_id = None
                if seconds > 0:
                    self._hide_id = self.root.after(int(seconds * 1000), self._auto_hide)
        except queue.Empty:
            pass
        except Exception:
            pass
        self.root.after(40, self._poll)

    def _auto_hide(self) -> None:
        self._hide_id = None
        try:
            self.root.withdraw()
        except Exception:
            pass
