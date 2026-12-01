import queue
import threading
import tkinter as tk
import traceback

from tkinter import messagebox, ttk


class TugasLatar:
    _aktif = set()

    @classmethod
    def cegah_tutup(cls, window):
        for tugas in tuple(cls._aktif):
            if tugas.parent.tk is window.tk:
                messagebox.showinfo(
                    "Proses berlangsung",
                    f"{tugas.judul}\n\nTunggu sampai proses selesai.",
                    parent=tugas.panel,
                )
                return True

        return False

    def __init__(self, parent, judul, proses, selesai):
        self.parent = parent
        self.judul = judul
        self.sebelumnya = parent.grab_current()
        self.selesai = selesai
        self.pesan = queue.Queue()
        self.berakhir = False

        self.panel = tk.Toplevel(parent)
        self.panel.title(judul)
        self.panel.transient(parent)
        self.panel.grab_set()
        self.panel.protocol(
            "WM_DELETE_WINDOW",
            lambda: self.cegah_tutup(parent),
        )

        ttk.Label(
            self.panel,
            text=judul + "\nDetail proses tersedia di Terminal.",
            padding=20,
        ).pack()

        self.bar = ttk.Progressbar(
            self.panel,
            mode="indeterminate",
        )
        self.bar.pack(fill="x", padx=20, pady=10)
        self.bar.start()

        self._aktif.add(self)

        self.pekerja = threading.Thread(
            target=self.jalankan,
            args=(proses,),
            daemon=True,
        )

        try:
            self.pekerja.start()
        except Exception:
            self.bersihkan()
            raise

        self.panel.after(100, self.periksa)

    def jalankan(self, proses):
        try:
            hasil = proses()
        except Exception as error:
            traceback.print_exc()
            self.pesan.put((
                False,
                str(error) or type(error).__name__,
            ))
        else:
            self.pesan.put((True, hasil))

    def bersihkan(self):
        if self.berakhir:
            return

        self.berakhir = True
        self._aktif.discard(self)

        self.bar.stop()
        self.panel.destroy()

        if (
            self.sebelumnya is not None
            and self.sebelumnya.winfo_exists()
        ):
            self.sebelumnya.grab_set()

    def periksa(self):
        if self.berakhir:
            return

        try:
            berhasil, hasil = self.pesan.get_nowait()
        except queue.Empty:
            self.panel.after(100, self.periksa)
            return

        self.bersihkan()

        if not berhasil:
            messagebox.showerror(
                "Proses gagal",
                hasil,
                parent=self.parent,
            )
            return

        try:
            self.selesai(hasil)
        except Exception as error:
            traceback.print_exc()
            messagebox.showerror(
                "Gagal menampilkan hasil",
                str(error) or type(error).__name__,
                parent=self.parent,
            )