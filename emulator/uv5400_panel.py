"""Open the native ECROS-5400UV LCD and control panel."""

import base64
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk

from .uv5400 import Uv5400Session, lcd_pixels


class Panel:
    def __init__(self, root):
        self.root = root
        self.session = Uv5400Session()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.queued = None
        self.closing = False
        self.keep_clock = tk.BooleanVar(value=True)

        root.title("ECROS-5400UV · Renode")
        root.configure(bg="#222a36")
        root.resizable(False, False)
        self.lcd = tk.Label(root, bg="#a4c9ec", borderwidth=0)
        self.lcd.pack(padx=22, pady=(22, 14))
        controls = tk.Frame(root, bg="#222a36")
        controls.pack(fill="x", padx=22)
        for label, key in (("MENU", "menu"), ("↑", "up"), ("↓", "down"), ("ENTER", "enter"), ("ESC", "esc")):
            button = ttk.Button(controls, text=label, command=lambda key=key: self.request(key=key))
            button.pack(side="left", expand=True, fill="x", padx=2)
        status_row = tk.Frame(root, bg="#222a36")
        status_row.pack(fill="x", padx=22, pady=14)
        ttk.Checkbutton(status_row, text="Виртуальное время", variable=self.keep_clock).pack(side="left")
        ttk.Button(status_row, text="Перезапуск", command=lambda: self.request(reset=True)).pack(side="right")
        self.status = tk.Label(root, bg="#222a36", fg="#d4e1ee", anchor="w")
        self.status.pack(fill="x", padx=22, pady=(0, 14))
        for symbol, key in (("m", "menu"), ("Up", "up"), ("Down", "down"), ("Return", "enter"), ("Escape", "esc")):
            root.bind(f"<{symbol}>", lambda event, key=key: self.request(key=key))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.paint_frame(bytes(1024))
        self.request(seconds=2)
        self.root.after(150, self.advance)

    def paint_frame(self, data):
        self.image = tk.PhotoImage(data=b"P6\n128 64\n255\n" + lcd_pixels(data), format="PPM").zoom(4)
        self.lcd.configure(image=self.image)

    def request(self, *, key=None, reset=False, seconds=0):
        if self.closing:
            return
        if self.pending is not None:
            if key is not None or reset:
                self.queued = (key, reset)
            return
        duration = seconds or (2 if reset else 1 if key else 0)
        self.status.configure(text="Renode выполняет прошивку…")
        self.pending = self.worker.submit(self.session.frame, seconds=duration, key=key, reset=reset)
        self.root.after(50, self.check_result)

    def check_result(self):
        if not self.pending.done():
            self.root.after(50, self.check_result)
            return
        if self.closing:
            self.worker.shutdown()
            self.session.close()
            self.root.destroy()
            return
        try:
            frame = self.pending.result()
            self.paint_frame(base64.b64decode(frame["data_base64"]))
            self.status.configure(text=f"Кадр LCD 128 × 64 · экран {frame['screen']}")
        except (OSError, RuntimeError, ValueError) as error:
            self.keep_clock.set(False)
            self.status.configure(text=str(error).splitlines()[0])
        finally:
            self.pending = None
        if self.queued is not None:
            key, reset = self.queued
            self.queued = None
            self.request(key=key, reset=reset)

    def advance(self):
        if self.closing:
            return
        if self.keep_clock.get() and self.pending is None:
            self.request(seconds=1)
        self.root.after(150, self.advance)

    def close(self):
        self.closing = True
        if self.pending is None:
            self.worker.shutdown()
            self.session.close()
            self.root.destroy()


def main():
    root = tk.Tk()
    Panel(root)
    root.mainloop()


if __name__ == "__main__":
    main()
