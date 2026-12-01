import queue
import threading
import tkinter as tk

from tkinter import messagebox, ttk


class TugasLatar:
    def __init__(
        self,
        parent,
        judul,
        proses,
        selesai,
    ):
        self.parent = parent
        self.sebelumnya = parent.grab_current()
        self.selesai = selesai
        self.pesan = queue.Queue()

        self.panel = tk.Toplevel(parent)
        self.panel.title(judul)
        self.panel.transient(parent)
        self.panel.grab_set()

        self.panel.protocol(
            "WM_DELETE_WINDOW",
            lambda: messagebox.showinfo(
                "Proses berlangsung",
                "Tunggu sampai proses selesai.",
                parent=self.panel,
            ),
        )

        ttk.Label(
            self.panel,
            text=(
                judul
                + "\nDetail proses tersedia di Terminal."
            ),
            padding=20,
        ).pack()

        self.bar = ttk.Progressbar(
            self.panel,
            mode="indeterminate",
        )
        self.bar.pack(
            fill="x",
            padx=20,
            pady=10,
        )
        self.bar.start()

        threading.Thread(
            target=self.jalankan,
            args=(proses,),
            daemon=True,
        ).start()

        self.panel.after(100, self.periksa)

    def jalankan(self, proses):
        try:
            self.pesan.put((True, proses()))
        except Exception as error:
            self.pesan.put((False, str(error)))

    def periksa(self):
        try:
            berhasil, hasil = self.pesan.get_nowait()
        except queue.Empty:
            self.panel.after(100, self.periksa)
            return

        self.bar.stop()
        self.panel.destroy()

        if (
            self.sebelumnya is not None
            and self.sebelumnya.winfo_exists()
        ):
            self.sebelumnya.grab_set()

        if berhasil:
            self.selesai(hasil)
        else:
            messagebox.showerror(
                "Proses gagal",
                hasil,
                parent=self.parent,
            )
            