"""Open the native ECROS-5400UV LCD and control panel."""

import argparse
import base64
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .uv5400 import ROOT, Uv5400Session, lcd_pixels
from .uv5400_serial import SerialCli
from .uv5400_storage import default_state_dir


DEFAULT_IMAGE = ROOT / "UV5400V0.5.07_RTC-ru-routes.hex"
BLANK = "Холостая проба"
OPTICAL_SAMPLES = {
    BLANK: (30000, 30000),
    "Темновой отсчёт": (1000, 1000),
    "Стандарт 1": (28000, 30000),
    "Стандарт 2": (24000, 30000),
    "Образец": (26000, 30000),
}
PANEL = (
    (("ФАЙЛ", 7), ("ПЕЧАТЬ", 13), ("ОЧИСТИТЬ", 19), ("ПАРАМЕТР", 18)),
    (("1", 23), ("2 ABC", 22), ("3 DEF", 21), ("↑", 20)),
    (("4 GHI", 17), ("5 JKL", 16), ("6 MNO", 15), ("↓", 14)),
    (("7 PQRS", 11), ("8 TUV", 10), ("9 WXYZ", 9), ("λ", 12)),
    (("−", 3), ("0", 5), (".", 4), ("НОЛЬ", 6)),
    (("ВЫХОД", 2), ("ВВОД", 1), ("СТАРТ/СТОП", 0)),
)


class Panel:
    def __init__(self, root, image=None, *, state_dir=None):
        self.root = root
        self.scratch = TemporaryDirectory(prefix="ecros-panel-")
        self.state_dir = state_dir if state_dir is not None else default_state_dir()
        self.session = self.new_session(image)
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.queued = deque()
        self.closing = False
        self.terminal = None
        self.serial = SerialCli()
        self.keep_clock = tk.BooleanVar(value=True)

        root.title("ECROS-5400UV · Renode")
        root.configure(bg="#222a36")
        root.resizable(False, False)
        self.lcd = tk.Label(root, bg="#a4c9ec", borderwidth=0)
        self.lcd.pack(padx=22, pady=(22, 14))
        controls = tk.Frame(root, bg="#222a36")
        controls.pack(fill="x", padx=22)
        for index in range(4):
            controls.columnconfigure(index, weight=1)
        for row, keys in enumerate(PANEL):
            for column, (label, key) in enumerate(keys):
                span = 2 if key == 0 else 1
                button = ttk.Button(controls, text=label, command=lambda key=key: self.request(key=key))
                button.grid(row=row, column=column, columnspan=span, sticky="ew", padx=2, pady=2)
        sample_row = ttk.Frame(root)
        sample_row.pack(fill="x", padx=22, pady=(10, 0))
        ttk.Label(sample_row, text="Виртуальная проба").pack(side="left", padx=(4, 8))
        self.sample = ttk.Combobox(sample_row, state="readonly", values=tuple(OPTICAL_SAMPLES))
        self.sample.set(BLANK)
        self.sample.pack(side="left")
        self.sample.bind("<<ComboboxSelected>>",
                         lambda event: self.request(sample_label=self.sample.get()))
        status_row = tk.Frame(root, bg="#222a36")
        status_row.pack(fill="x", padx=22, pady=14)
        ttk.Checkbutton(status_row, text="Виртуальное время", variable=self.keep_clock).pack(side="left")
        ttk.Button(status_row, text="Перезапуск", command=lambda: self.request(reset=True)).pack(side="right")
        ttk.Button(status_row, text="Открыть HEX", command=self.open_image).pack(side="right", padx=6)
        ttk.Button(status_row, text="Терминал CLI", command=self.open_terminal).pack(side="right")
        self.status = tk.Label(root, bg="#222a36", fg="#d4e1ee", anchor="w")
        self.status.pack(fill="x", padx=22, pady=(0, 14))
        self.finish_wavelengths = ttk.Button(root, text="Готово · к обнулению",
                                             command=lambda: self.request(finish_wavelengths=True))
        self.finish_wavelengths.pack(pady=(0, 8))
        self.finish_wavelengths.state(["disabled"])
        for digit, key in enumerate((5, 23, 22, 21, 17, 16, 15, 11, 10, 9)):
            root.bind(str(digit), lambda event, key=key: self.request(key=key))
        for symbol, key in (("period", 4), ("comma", 4), ("BackSpace", 19)):
            root.bind(f"<{symbol}>", lambda event, key=key: self.request(key=key))
        for symbol, key in (("Up", 20), ("Down", 14), ("Return", 1), ("Escape", 2),
                            ("space", 0), ("z", 6), ("l", 12), ("p", 13), ("f", 7)):
            root.bind(f"<{symbol}>", lambda event, key=key: self.request(key=key))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.paint_frame(bytes(1024))
        self.request(seconds=2)
        self.root.after(150, self.advance)

    def open_image(self):
        if self.pending is not None:
            self.keep_clock.set(False)
            self.status.configure(text="Дождитесь текущего кадра и снова нажмите «Открыть HEX».")
            return
        name = filedialog.askopenfilename(filetypes=[("Intel HEX", "*.hex")])
        if name:
            if not self.close_session():
                return
            self.session = self.new_session(Path(name))
            self.sample.set(BLANK)
            self.keep_clock.set(True)
            self.request(seconds=2)

    def new_session(self, image):
        return Uv5400Session(config=Path(self.scratch.name) / "renode.conf", image=image,
                             state_dir=self.state_dir)

    def paint_frame(self, data):
        self.image = tk.PhotoImage(data=b"P6\n128 64\n255\n" + lcd_pixels(data), format="PPM").zoom(4)
        self.lcd.configure(image=self.image)

    def open_terminal(self):
        if self.terminal is not None and self.terminal.winfo_exists():
            self.terminal.lift()
            return
        self.terminal = tk.Toplevel(self.root)
        self.terminal.title("ECROS-5400UV · Терминал CLI")
        transport = ttk.Frame(self.terminal)
        transport.pack(fill="x", padx=10, pady=(10, 0))
        ttk.Label(transport, text="UART · 115200, 8N1").pack(side="left")
        virtual = "Renode · USART3"
        port = ttk.Combobox(transport, state="readonly", values=(virtual, *self.serial.devices()))
        port.set(virtual)
        port.pack(side="left", padx=8)
        ttk.Button(transport, text="Обновить COM-порты",
                   command=lambda: port.configure(values=(virtual, *self.serial.devices()))).pack(side="left")
        self.transcript = tk.Text(self.terminal, width=72, height=18, state="disabled", wrap="word")
        self.transcript.pack(fill="both", expand=True, padx=10, pady=8)
        entry = ttk.Entry(self.terminal)
        entry.pack(fill="x", padx=10, pady=(0, 10))
        entry.focus_set()

        def submit(_event):
            command = entry.get().strip()
            if command:
                entry.delete(0, "end")
                self.terminal_write(f"TX  {command}\n")
                device = None if port.get() == virtual else port.get()
                self.request(command=command, device=device)
            return "break"

        entry.bind("<Return>", submit)

    def terminal_write(self, message):
        if self.terminal is not None and self.terminal.winfo_exists():
            self.transcript.configure(state="normal")
            self.transcript.insert("end", message)
            self.transcript.see("end")
            self.transcript.configure(state="disabled")

    def request(self, *, key=None, reset=False, seconds=0, command=None, device=None,
                finish_wavelengths=False, sample_label=None):
        if self.closing:
            return
        if self.pending is not None:
            if reset:
                self.queued.clear()
            if key is not None or reset or command is not None or finish_wavelengths or sample_label is not None:
                self.queued.append(dict(key=key, reset=reset, command=command, device=device,
                                        finish_wavelengths=finish_wavelengths, sample_label=sample_label))
            return
        if reset:
            self.sample.set(BLANK)
        if sample_label is not None:
            self.sample.set(sample_label)
        self.status.configure(text="Renode выполняет прошивку…")
        self.pending_command = command
        if command is None:
            duration = seconds or (2 if reset else 1 if key is not None else 0)
            self.pending = self.worker.submit(self.session.frame, seconds=duration, key=key, reset=reset,
                                              finish_wavelengths=finish_wavelengths,
                                              adc_samples=OPTICAL_SAMPLES.get(sample_label))
        elif device is None:
            self.pending = self.worker.submit(self.session.cli, command)
        else:
            self.pending = self.worker.submit(self.serial.exchange, device, command)
        self.root.after(50, self.check_result)

    def check_result(self):
        if not self.pending.done():
            self.root.after(50, self.check_result)
            return
        if self.closing:
            self.pending = None
            self.finish_close()
            return
        try:
            result = self.pending.result()
            if self.pending_command is None:
                self.paint_frame(base64.b64decode(result["data_base64"]))
                screen = result["screen"]
                self.finish_wavelengths.state(["!disabled"] if screen == 13 else ["disabled"])
                hint = {13: "ВВОД · изменить λ   Готово · перейти к обнулению",
                        14: "ВВОД · подтвердить λ   ВЫХОД · отменить правку"}.get(screen)
                self.status.configure(text=hint or f"Кадр LCD 128 × 64 · экран {screen}")
            else:
                if result:
                    self.terminal_write("RX  " + result + "\n")
                message = "Ответ CLI получен" if result.endswith(">") else "Приглашение CLI не получено"
                if not result.endswith(">"):
                    self.terminal_write(message + "\n")
                self.status.configure(text=message)
        except (OSError, RuntimeError, ValueError) as error:
            message = str(error).splitlines()[0]
            if self.pending_command is None:
                self.keep_clock.set(False)
            else:
                self.terminal_write(message + "\n")
            self.status.configure(text=message)
        finally:
            self.pending = None
        if self.queued:
            self.request(**self.queued.popleft())

    def advance(self):
        if self.closing:
            return
        if self.keep_clock.get() and self.pending is None:
            self.request(seconds=1)
        self.root.after(150, self.advance)

    def close(self):
        self.closing = True
        self.queued.clear()
        if self.pending is None:
            self.finish_close()

    def close_session(self):
        try:
            self.session.close()
        except (OSError, RuntimeError, ValueError) as error:
            self.keep_clock.set(False)
            self.status.configure(text="Сохранение памяти не завершено. Можно повторить.")
            messagebox.showerror("Не удалось сохранить SPI Flash", str(error), parent=self.root)
            return False
        return True

    def finish_close(self):
        if not self.close_session():
            self.closing = False
            return
        self.worker.shutdown()
        self.serial.close()
        self.scratch.cleanup()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    local_image = ROOT / "emulator/traces/uv5400_routes/release" / DEFAULT_IMAGE.name
    default = DEFAULT_IMAGE if DEFAULT_IMAGE.is_file() else local_image if local_image.is_file() else None
    parser.add_argument("--image", type=Path, default=default)
    parser.add_argument("--state-dir", type=Path, help="Override the directory for virtual SPI flash profiles.")
    parser.add_argument("--smoke-report", type=Path)
    parser.add_argument("--verify-restart", choices=("save", "open"), help=argparse.SUPPRESS)
    parser.add_argument("--verification-output", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.verify_restart:
        if args.state_dir is None or args.verification_output is None:
            parser.error("--verify-restart requires --state-dir and --verification-output")
        from .uv5400_verify_restart import verify_restart

        verify_restart(args.image, args.state_dir, args.verification_output, args.verify_restart)
        return
    if args.smoke_report:
        with TemporaryDirectory(prefix="ecros-smoke-") as directory:
            session = Uv5400Session(config=Path(directory) / "renode.conf", image=args.image)
            try:
                frame = session.frame(seconds=6)
                if frame["screen"] != 1 or not frame["display_enabled"] or not frame["pixels_on"]:
                    raise RuntimeError("Renode did not render the diagnostic screen.")
                session.frame(adc_samples=OPTICAL_SAMPLES["Темновой отсчёт"])
            finally:
                session.close()
        args.smoke_report.write_text(json.dumps(frame, indent=2) + "\n", encoding="utf-8")
        return
    root = tk.Tk()
    Panel(root, args.image, state_dir=args.state_dir)
    root.mainloop()


if __name__ == "__main__":
    main()
