import csv
import json
import os
import tempfile
from pathlib import Path
from tkinter import Tk, Toplevel, Label, Button, messagebox
from PIL import Image, ImageOps, ImageTk


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "dataset"
STATE = ROOT / "keputusan_seleksi.json"


def simpan(path, tulis):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                     dir=path.parent, delete=False) as f:
        try:
            tulis(f)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            Path(f.name).unlink(missing_ok=True)
            raise
    os.replace(f.name, path)


def dialog(root, judul, contoh, opsi, dataset=DATA):
    win = Toplevel(root)
    win.title(judul)
    win.transient(root)
    win.grab_set()
    Label(win, text=judul).grid(row=0, column=0, columnspan=len(contoh))
    hasil = []
    def pilih(nilai):
        hasil.append(nilai)
        win.destroy()
    for col, rel in enumerate(contoh):
        with Image.open(dataset / rel) as src:
            foto = ImageOps.exif_transpose(src).convert("RGB")
            foto.thumbnail((235, 240))
            thumb = ImageTk.PhotoImage(foto)
        widget = Label(win, image=thumb, text=rel, compound="top", wraplength=230)
        widget.image = thumb
        widget.grid(row=1, column=col)
    for i, (teks, nilai) in enumerate(opsi):
        Button(win, text=teks, command=lambda v=nilai: pilih(v)).grid(
            row=i+2, column=0, columnspan=len(contoh), sticky="ew")
    win.wait_window()
    return hasil[0] if hasil else "selesai"


def baca_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {"pasangan": {}, "label": {}}
