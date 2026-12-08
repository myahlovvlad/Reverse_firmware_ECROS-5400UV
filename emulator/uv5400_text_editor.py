"""Native dictionary editor for the ECROS-5400UV."""

import base64
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .uv5400 import lcd_pixels
from .uv5400_localization import preview, save_dictionary


SCREENS = {
    "Диагностика": "diagnostic",
    "Прогрев": "warmup",
    "Главное меню": "menu",
    "Фотометрия": "photometric",
    "Режим фотометрии": "photometric-mode",
}


class Editor:
    def __init__(self, root, catalogue):
        self.root = root
        self.catalogue = catalogue
        self.edits = {}
        self.visible = []
        self.selected = None
        self.loading = False
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.last_saved = {}
        self.text = tk.StringVar()
        self.search = tk.StringVar()
        self.screen = tk.StringVar(value="Диагностика")
        self.status = tk.StringVar(value=f"{len(catalogue.rows)} строк в русском словаре")

        root.title("ECROS-5400UV · Редактор надписей")
        root.minsize(850, 430)
        root.protocol("WM_DELETE_WINDOW", self.close)
        work = ttk.Frame(root, padding=16)
        work.pack(fill="both", expand=True)
        work.columnconfigure(1, weight=1)
        work.rowconfigure(1, weight=1)
        toolbar = ttk.Frame(work)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        for name, action in (("Открыть словарь", self.open_dictionary),
                             ("Сохранить словарь", self.save),
                             ("Экспорт HEX", self.export)):
            ttk.Button(toolbar, text=name, command=action).pack(side="left", padx=(0, 6))

        left = ttk.Frame(work)
        left.grid(row=1, column=0, sticky="nsw", padx=(0, 14))
        ttk.Label(left, text="Поиск по ID и тексту").pack(anchor="w")
        ttk.Entry(left, textvariable=self.search, width=34).pack(fill="x", pady=(2, 6))
        items = ttk.Frame(left)
        items.pack(fill="both", expand=True)
        self.listing = tk.Listbox(items, width=33, height=18, exportselection=False)
        self.listing.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(items, command=self.listing.yview)
        scrollbar.pack(side="right", fill="y")
        self.listing.configure(yscrollcommand=scrollbar.set)
        self.listing.bind("<<ListboxSelect>>", self.select)

        right = ttk.Frame(work)
        right.grid(row=1, column=1, sticky="nsew")
        self.source = ttk.Label(right, wraplength=500)
        self.source.pack(anchor="w")
        ttk.Label(right, text="Русская надпись").pack(anchor="w", pady=(8, 2))
        self.entry = ttk.Entry(right, textvariable=self.text)
        self.entry.pack(fill="x")
        preview_row = ttk.Frame(right)
        preview_row.pack(fill="x", pady=(12, 6))
        ttk.Combobox(preview_row, state="readonly", textvariable=self.screen,
                     values=list(SCREENS), width=19).pack(side="left")
        self.preview_button = ttk.Button(preview_row, text="Показать на LCD", command=self.start_preview)
        self.preview_button.pack(side="left", padx=6)
        self.lcd = tk.Label(right, bg="#a4c9ec", borderwidth=0)
        self.lcd.pack(anchor="w")
        self.paint(bytes(1024))
        ttk.Label(work, textvariable=self.status, wraplength=795).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.search.trace_add("write", self.filter)
        self.text.trace_add("write", self.edit)
        self.filter()

    def filter(self, *_):
        query = self.search.get().strip().casefold()
        previous = self.selected
        self.listing.delete(0, "end")
        self.visible = []
        for text_id, (english, russian) in self.catalogue.rows.items():
            display = self.edits.get(text_id, russian)
            if query in f"{text_id} {english} {display}".casefold():
                self.visible.append(text_id)
                self.listing.insert("end", f"{text_id:03d}  {english}")
        if self.visible:
            index = self.visible.index(previous) if previous in self.visible else 0
            self.listing.selection_set(index)
            self.listing.see(index)
        self.select()

    def select(self, *_):
        selected = self.listing.curselection()
        self.loading = True
        try:
            self.selected = self.visible[selected[0]] if selected else None
            if self.selected is None:
                self.source.configure(text="Строки не найдены")
                self.entry.configure(state="disabled")
                self.text.set("")
            else:
                english, russian = self.catalogue.rows[self.selected]
                self.source.configure(text=f"ID {self.selected} · {english}")
                self.entry.configure(state="normal")
                self.text.set(self.edits.get(self.selected, russian))
        finally:
            self.loading = False

    def edit(self, *_):
        if self.loading or self.selected is None:
            return
        value = self.text.get()
        if value == self.catalogue.rows[self.selected][1]:
            self.edits.pop(self.selected, None)
        else:
            self.edits[self.selected] = value
        self.status.set(f"Изменено строк: {len(self.edits)} · символов в строке: {len(value)}")

    def discard_confirmed(self):
        return self.edits == self.last_saved or messagebox.askyesno(
            "Несохранённый словарь", "Отбросить несохранённые изменения?", parent=self.root)

    def open_dictionary(self):
        if not self.discard_confirmed():
            return
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("Словарь JSON", "*.json")])
        if path:
            try:
                self.edits = self.catalogue.load_edits(Path(path))
                self.last_saved = self.edits.copy()
                self.filter()
                self.status.set(f"Открыт словарь {Path(path).name}")
            except (OSError, ValueError) as error:
                self.show_error(error)

    def save(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json",
                                            filetypes=[("Словарь JSON", "*.json")])
        if path:
            try:
                for text_id, value in self.edits.items():
                    self.catalogue.replacement(text_id, value)
                save_dictionary(self.catalogue, self.edits, Path(path))
                self.last_saved = self.edits.copy()
                self.status.set(f"Сохранён словарь {Path(path).name}")
            except (OSError, ValueError) as error:
                self.show_error(error)

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".hex",
                                            initialfile="UV5400V0.5.07_RTC-ru.hex",
                                            filetypes=[("Intel HEX", "*.hex")])
        if path:
            try:
                self.catalogue.export(self.edits, Path(path))
                self.status.set(f"Создан {Path(path).name}")
            except (OSError, RuntimeError, ValueError) as error:
                self.show_error(error)

    def start_preview(self):
        if self.pending is None:
            self.preview_button.configure(state="disabled")
            self.status.set("Renode загружает изменённый HEX…")
            self.pending = self.worker.submit(self.capture, self.edits.copy(), SCREENS[self.screen.get()])
            self.root.after(100, self.check_preview)

    def capture(self, edits, screen):
        with TemporaryDirectory(prefix="uv5400-text-preview-") as directory:
            folder = Path(directory)
            image = folder / "edited.hex"
            self.catalogue.export(edits, image)
            return preview(image, screen, folder)

    def check_preview(self):
        if not self.pending.done():
            self.root.after(100, self.check_preview)
            return
        try:
            frame = self.pending.result()
            self.paint(base64.b64decode(frame["data_base64"]))
            self.status.set(f"Кадр Renode · 128 × 64 · экран {frame['screen']}")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.show_error(error)
        finally:
            self.pending = None
            self.preview_button.configure(state="normal")

    def paint(self, data):
        self.image = tk.PhotoImage(data=b"P6\n128 64\n255\n" + lcd_pixels(data), format="PPM").zoom(4)
        self.lcd.configure(image=self.image)

    def show_error(self, error):
        self.status.set(str(error).splitlines()[0])

    def close(self):
        if self.pending is not None:
            self.status.set("Дождитесь завершения предпросмотра Renode.")
            return
        if self.discard_confirmed():
            self.worker.shutdown(wait=False)
            self.root.destroy()


def open_editor(catalogue):
    root = tk.Tk()
    Editor(root, catalogue)
    root.mainloop()
