import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageOps, ImageTk

from model_anotasi import ModelAnotasi
from tugas_latar import TugasLatar


class JendelaDeteksi:
    WARNA = {
        "Blight": "#ffcc00",
        "Common Rust": "#ff8060",
        "Gray Leaf Spot": "#55ddff",
    }

    def __init__(self, parent):
        self.model = ModelAnotasi()
        self.model_path = None
        self.gambar = None
        self.kotak = []

        self.window = tk.Toplevel(parent)
        self.window.title("Deteksi Penyakit Daun Jagung")
        self.window.geometry("1050x750")
        self.window.transient(parent)
        self.window.grab_set()
        self.window.protocol("WM_DELETE_WINDOW", self.tutup)

        self.info_model = tk.StringVar(
            master=self.window,
            value="Model belum dipilih.",
        )
        self.info = tk.StringVar(
            master=self.window,
            value="Pilih model dan buka foto.",
        )

        bar = ttk.Frame(self.window, padding=10)
        bar.pack(fill="x")

        for teks, perintah in (
            ("Pilih Model", self.pilih_model),
            ("Buka Foto", self.buka_foto),
            ("Deteksi", self.deteksi),
        ):
            ttk.Button(
                bar,
                text=teks,
                command=perintah,
            ).pack(side="left", padx=4)

        ttk.Label(
            self.window,
            textvariable=self.info_model,
            wraplength=950,
        ).pack(anchor="w", padx=14)

        ttk.Label(
            self.window,
            textvariable=self.info,
            wraplength=950,
        ).pack(anchor="w", padx=14, pady=8)

        self.canvas = tk.Canvas(
            self.window,
            background="#252525",
            highlightthickness=0,
        )
        self.canvas.pack(
            fill="both",
            expand=True,
            padx=12,
        )
        self.canvas.bind("<Configure>", self.gambar_ulang)

        ttk.Label(
            self.window,
            text=(
                "Confidence adalah skor model. "
                "Tidak adanya kotak belum memastikan daun sehat."
            ),
            wraplength=950,
        ).pack(padx=12, pady=10)

    def pilih_model(self):
        path = filedialog.askopenfilename(
            parent=self.window,
            title="Pilih best.pt hasil pelatihan proyek",
            filetypes=[("Bobot YOLO", "*.pt")],
        )

        if not path:
            return

        self.model_path = path
        self.kotak = []
        self.info_model.set(f"Model dipilih: {path}")
        self.info.set(
            "Klik Deteksi untuk memeriksa foto dengan model ini."
        )
        self.gambar_ulang()

    def buka_foto(self):
        path = filedialog.askopenfilename(
            parent=self.window,
            title="Pilih foto daun jagung",
            filetypes=[
                (
                    "Gambar",
                    "*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff",
                ),
                ("Semua file", "*"),
            ],
        )

        if not path:
            return

        try:
            with Image.open(path) as sumber:
                gambar = ImageOps.exif_transpose(sumber).convert("RGB")

        except (
            OSError,
            ValueError,
            SyntaxError,
            Image.DecompressionBombError,
        ) as error:
            messagebox.showerror(
                "Gagal membuka foto",
                str(error),
                parent=self.window,
            )
            return

        self.gambar = gambar
        self.kotak = []
        self.info.set(
            f"Foto: {Path(path).name} — belum dideteksi."
        )
        self.gambar_ulang()

    def deteksi(self):
        if self.gambar is None or self.model_path is None:
            messagebox.showinfo(
                "Data belum lengkap",
                "Pilih model dan buka foto terlebih dahulu.",
                parent=self.window,
            )
            return

        confidence = simpledialog.askfloat(
            "Ambang deteksi",
            "Confidence antara 0,01 dan 0,99:",
            initialvalue=0.25,
            minvalue=0.01,
            maxvalue=0.99,
            parent=self.window,
        )

        if confidence is None:
            return

        gambar = self.gambar.copy()
        model_path = self.model_path

        self.kotak = []
        self.info.set(
            "Belum ada hasil baru. "
            "Jika proses gagal, periksa pesan kesalahan."
        )
        self.gambar_ulang()

        self.tugas = TugasLatar(
            self.window,
            "Mendeteksi area bercak",
            lambda: self.model.usulkan(
                model_path,
                gambar,
                confidence,
            ),
            lambda hasil: self.terima_hasil(
                hasil,
                confidence,
            ),
        )

    def terima_hasil(self, kotak, confidence):
        self.kotak = kotak

        if kotak:
            self.info.set(
                f"Terdeteksi {len(kotak)} area gejala target. "
                f"Ambang confidence: {confidence:.2f}."
            )
        else:
            self.info.set(
                "Gejala target tidak terdeteksi pada "
                f"ambang confidence {confidence:.2f}."
            )

        self.gambar_ulang()

    def gambar_ulang(self, event=None):
        self.canvas.delete("all")

        if self.gambar is None:
            return

        lebar, tinggi = self.gambar.size

        skala = min(
            max(1, self.canvas.winfo_width()) / lebar,
            max(1, self.canvas.winfo_height()) / tinggi,
        )

        w = max(1, int(lebar * skala))
        h = max(1, int(tinggi * skala))
        sx, sy = w / lebar, h / tinggi

        self.foto = ImageTk.PhotoImage(
            self.gambar.resize(
                (w, h),
                Image.Resampling.LANCZOS,
            ),
            master=self.window,
        )

        self.canvas.create_image(
            0,
            0,
            image=self.foto,
            anchor="nw",
        )

        for nomor, item in enumerate(self.kotak, start=1):
            x1, y1, x2, y2 = item["xyxy"]
            warna = self.WARNA.get(item["kelas"], "white")

            self.canvas.create_rectangle(
                x1 * sx,
                y1 * sy,
                x2 * sx,
                y2 * sy,
                outline=warna,
                width=2,
            )

            self.canvas.create_text(
                x1 * sx + 2,
                y1 * sy + 2,
                text=(
                    f"{nomor}. {item['kelas']} "
                    f"{item['confidence']:.2f}"
                ),
                anchor="nw",
                fill=warna,
                font=("Helvetica", 11, "bold"),
            )

    def tutup(self):
        if not TugasLatar.cegah_tutup(self.window):
            self.window.destroy()