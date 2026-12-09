import csv
import json
import tkinter as tk

from pathlib import Path
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from penyimpanan_anotasi import PenyimpananAnotasi

from tkinter import filedialog, simpledialog

from model_anotasi import ModelAnotasi
from tugas_latar import TugasLatar


class JendelaAnotasi:
    def __init__(self, parent, folder):
        self.repo = PenyimpananAnotasi(folder)
        manifest = Path(folder) / "daftar_anotasi.csv"

        with manifest.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            self.rows = list(csv.DictReader(file))

        if not self.rows:
            raise ValueError("Daftar anotasi kosong.")

        wajib = {
            "file_ekspor",
            "kategori_asal",
            "bagian",
            "sha256",
        }

        if not wajib.issubset(self.rows[0]):
            raise ValueError(
                "Kolom daftar anotasi belum lengkap."
            )

        self.window = tk.Toplevel(parent)
        self.window.title("Anotasi Area Bercak")
        self.window.geometry("1100x760")
        self.window.transient(parent)
        self.window.grab_set()
        self.window.protocol(
            "WM_DELETE_WINDOW",
            self.tutup,
        )

        self.posisi = -1
        self.gambar = None
        self.kotak = []
        self.kotor = False
        self.awal = None

        self.kelas = tk.StringVar(
            value=self.repo.KELAS[0]
        )
        self.status = tk.StringVar(value="draf")
        self.info = tk.StringVar()
        self.info = tk.StringVar()
        self.pasang_filter()

        ttk.Label(
            self.window,
            textvariable=self.info,
            wraplength=1000,
        ).pack(pady=8)

        aksi = ttk.Frame(self.window)
        aksi.pack(fill="x", padx=10)

        ttk.Label(
            aksi,
            text="Label kotak",
        ).pack(side="left")

        ttk.Combobox(
            aksi,
            textvariable=self.kelas,
            values=self.repo.KELAS,
            state="readonly",
            width=20,
        ).pack(side="left", padx=5)

        ttk.Label(
            aksi,
            text="Status gambar",
        ).pack(side="left")

        pilihan = ttk.Combobox(
            aksi,
            textvariable=self.status,
            values=self.repo.STATUS,
            state="readonly",
            width=12,
        )
        pilihan.pack(side="left", padx=5)
        pilihan.bind(
            "<<ComboboxSelected>>",
            self.ubah_status,
        )

        ttk.Button(
            aksi,
            text="Simpan",
            command=self.simpan,
        ).pack(side="left")

        ttk.Button(
            aksi,
            text="Usulkan Kotak",
            command=self.usulkan_otomatis,
        ).pack(side="left", padx=6)

        ttk.Label(
            self.window,
            text=(
                "Tarik mouse untuk membuat kotak. "
                "Negatif berarti sudah diperiksa "
                "dan tidak ada gejala target."
            ),
            wraplength=1000,
        ).pack(pady=5)

        badan = ttk.Frame(self.window)
        badan.pack(
            fill="both",
            expand=True,
            padx=10,
        )

        self.canvas = tk.Canvas(
            badan,
            background="#252525",
            highlightthickness=0,
        )
        self.canvas.pack(
            side="left",
            fill="both",
            expand=True,
        )

        samping = ttk.Frame(badan)
        samping.pack(
            side="right",
            fill="y",
            padx=8,
        )

        self.daftar = tk.Listbox(
            samping,
            width=28,
            exportselection=False,
        )
        self.daftar.pack(
            fill="both",
            expand=True,
        )

        ttk.Button(
            samping,
            text="Hapus kotak terpilih",
            command=self.hapus,
        ).pack(pady=5)

        self.canvas.bind(
            "<Configure>",
            self.gambar_ulang,
        )
        self.canvas.bind(
            "<ButtonPress-1>",
            self.mulai_kotak,
        )
        self.canvas.bind(
            "<B1-Motion>",
            self.tarik,
        )
        self.canvas.bind(
            "<ButtonRelease-1>",
            self.akhir_kotak,
        )

        nav = ttk.Frame(self.window)
        nav.pack(pady=10)

        ttk.Button(
            nav,
            text="Sebelumnya",
            command=lambda: self.pindah(-1),
        ).pack(side="left", padx=4)

        ttk.Button(
            nav,
            text="Berikutnya",
            command=lambda: self.pindah(1),
        ).pack(side="left", padx=4)

        ttk.Button(
            nav,
            text="Cari yang belum selesai",
            command=self.cari_belum,
        ).pack(side="left", padx=4)

        self.buka(0)

    def ubah_status(self, event=None):
        self.kotor = True

    def pasang_filter(self):
        self.semua_rows = self.rows
        self.filter_aktif = ("Semua", "Semua")

        self.filter_bagian = tk.StringVar(self.window, value="Semua")
        self.filter_kategori = tk.StringVar(self.window, value="Semua")

        bar = ttk.Frame(self.window)
        bar.pack(fill="x", padx=10, pady=6)

        kategori = sorted({
            row["kategori_asal"] for row in self.semua_rows
        })

        for judul, variabel, opsi in (
            ("Bagian dataset", self.filter_bagian,
             ("Semua", "Train", "Validasi", "Test")),
            ("Kategori sumber", self.filter_kategori,
             ("Semua", *kategori)),
        ):
            ttk.Label(bar, text=judul).pack(side="left")

            pilihan = ttk.Combobox(
                bar,
                textvariable=variabel,
                values=opsi,
                state="readonly",
                width=16,
            )
            pilihan.pack(side="left", padx=(4, 12))
            pilihan.bind("<<ComboboxSelected>>", self.ubah_filter)

    def ubah_filter(self, event=None):
        bagian = self.filter_bagian.get()
        kategori = self.filter_kategori.get()

        if (bagian, kategori) == self.filter_aktif:
            return

        kode = {
            "Semua": None,
            "Train": "train",
            "Validasi": "val",
            "Test": "test",
        }[bagian]

        cocok = [
            row for row in self.semua_rows
            if (kode is None or row["bagian"] == kode)
            and (kategori == "Semua" or row["kategori_asal"] == kategori)
        ]

        if not cocok:
            messagebox.showinfo(
                "Anotasi",
                "Tidak ada gambar untuk pilihan ini.",
                parent=self.window,
            )
        elif self.boleh_pindah() and self.buka(0, daftar=cocok):
            self.filter_aktif = (bagian, kategori)
            return

        # Kembalikan pilihan jika pengguna membatalkan perpindahan
        # atau gambar pertama pada daftar baru gagal dibuka.
        self.filter_bagian.set(self.filter_aktif[0])
        self.filter_kategori.set(self.filter_aktif[1])

    def buka(self, posisi, daftar=None):
        rows = self.rows if daftar is None else daftar

        try:
            row = rows[posisi]
            path, _ = self.repo.lokasi(row)

            with Image.open(path) as sumber:
                gambar = sumber.convert("RGB")

            status, kotak, versi = self.repo.baca(row, gambar.size)

        except (OSError, ValueError, KeyError, TypeError) as error:
            messagebox.showerror(
                "Gagal membuka",
                str(error),
                parent=self.window,
            )
            return False

        self.rows = rows
        self.posisi = posisi
        self.gambar = gambar
        self.kotak = kotak
        self.versi = versi
        self.status.set(status)
        self.kotor = False
        self.awal = None

        if row["kategori_asal"] in self.repo.KELAS:
            self.kelas.set(row["kategori_asal"])

        self.info.set(
            f"{posisi + 1}/{len(rows)}"
            f" | {row['bagian']}"
            f" | Kategori sumber: {row['kategori_asal']}\n"
            f"{row['file_ekspor']}"
        )

        self.gambar_ulang()
        return True

    def gambar_ulang(self, event=None):
        if self.gambar is None:
            return

        lebar, tinggi = self.gambar.size

        skala = min(
            max(1, self.canvas.winfo_width()) / lebar,
            max(1, self.canvas.winfo_height()) / tinggi,
        )

        w = max(1, int(lebar * skala))
        h = max(1, int(tinggi * skala))

        self.sx = w / lebar
        self.sy = h / tinggi
        self.awal = None

        tampilan = self.gambar.resize(
            (w, h),
            Image.Resampling.LANCZOS,
        )

        self.foto = ImageTk.PhotoImage(
            tampilan,
            master=self.window,
        )

        self.canvas.delete("all")
        self.canvas.create_image(
            0,
            0,
            image=self.foto,
            anchor="nw",
        )

        self.daftar.delete(0, "end")

        for nomor, item in enumerate(self.kotak, 1):
            x1, y1, x2, y2 = item["xyxy"]

            self.canvas.create_rectangle(
                x1 * self.sx,
                y1 * self.sy,
                x2 * self.sx,
                y2 * self.sy,
                outline="#ffcc00",
                width=2,
            )

            self.canvas.create_text(
                x1 * self.sx + 2,
                y1 * self.sy + 2,
                text=str(nomor),
                fill="#ffcc00",
                anchor="nw",
            )

            self.daftar.insert(
                "end",
                f"{nomor}. {item['kelas']}",
            )

    def titik(self, event):
        w, h = self.gambar.size

        return (
            min(w, max(0, event.x / self.sx)),
            min(h, max(0, event.y / self.sy)),
        )

    def mulai_kotak(self, event):
        if self.gambar is None:
            return

        w, h = self.gambar.size

        if (
            0 <= event.x < w * self.sx
            and 0 <= event.y < h * self.sy
        ):
            self.awal = self.titik(event)
            self.label_drag = self.kelas.get()

    def tarik(self, event):
        if self.awal is None:
            return

        x1, y1 = self.awal
        x2, y2 = self.titik(event)

        self.canvas.delete("sementara")
        self.canvas.create_rectangle(
            x1 * self.sx,
            y1 * self.sy,
            x2 * self.sx,
            y2 * self.sy,
            outline="#00ffff",
            width=2,
            tags="sementara",
        )

    def akhir_kotak(self, event):
        if self.awal is None:
            return

        x1, y1 = self.awal
        x2, y2 = self.titik(event)

        x1, x2 = sorted((x1, x2))
        y1, y2 = sorted((y1, y2))
        self.awal = None

        if x2 - x1 >= 1 and y2 - y1 >= 1:
            self.kotak.append({
                "kelas": self.label_drag,
                "xyxy": [x1, y1, x2, y2],
            })

            self.status.set("draf")
            self.kotor = True

        self.gambar_ulang()

    def hapus(self):
        pilihan = self.daftar.curselection()

        if pilihan:
            self.kotak.pop(pilihan[0])
            self.status.set("draf")
            self.kotor = True
            self.gambar_ulang()

    def simpan(self):
        if self.gambar is None:
            return False

        try:
            self.versi = self.repo.simpan(
                self.rows[self.posisi],
                self.gambar.size,
                self.status.get(),
                self.kotak,
                self.versi,
            )

        except (OSError, ValueError) as error:
            messagebox.showerror(
                "Gagal menyimpan",
                str(error),
                parent=self.window,
            )
            return False

        self.kotor = False

        informasi = self.info.get().split("\nTersimpan")[0]
        self.info.set(informasi + "\nTersimpan")

        return True

    def boleh_pindah(self):
        if not self.kotor:
            return True

        jawaban = messagebox.askyesnocancel(
            "Perubahan anotasi",
            "Simpan perubahan sebelum meninggalkan gambar?",
            parent=self.window,
        )

        if jawaban is None:
            return False

        return self.simpan() if jawaban else True

    def pindah(self, langkah):
        tujuan = self.posisi + langkah

        if (
            0 <= tujuan < len(self.rows)
            and self.boleh_pindah()
        ):
            self.buka(tujuan)

    def cari_belum(self):
        if not self.boleh_pindah():
            return

        for langkah in range(1, len(self.rows) + 1):
            i = (self.posisi + langkah) % len(self.rows)
            _, label = self.repo.lokasi(self.rows[i])

            try:
                data = (
                    json.loads(label.read_text(encoding="utf-8"))
                    if label.exists()
                    else {}
                )
            except (OSError, ValueError):
                self.buka(i)
                return

            if data.get("status") not in ("selesai", "negatif"):
                self.buka(i)
                return

        messagebox.showinfo(
            "Anotasi",
            "Semua gambar sudah ditandai selesai atau negatif.",
            parent=self.window,
        )

    def usulkan_otomatis(self):
        if self.gambar is None:
            return

        row = self.rows[self.posisi]

        if row["bagian"] != "train":
            messagebox.showinfo(
                "Anotasi data evaluasi",
                "Fitur usulan model digunakan pada gambar train.\n"
                "Periksa dan anotasi data val serta test "
                "secara independen.",
                parent=self.window,
            )
            return

        if self.kotak or self.status.get() != "draf":
            lanjut = messagebox.askyesno(
                "Ganti anotasi pada tampilan?",
                "Usulan model akan mengganti kotak yang "
                "sedang ditampilkan dan mengubah status "
                "menjadi draf.\n\n"
                "Lanjutkan?",
                parent=self.window,
            )

            if not lanjut:
                return

        model_path = filedialog.askopenfilename(
            parent=self.window,
            title="Pilih best.pt hasil pelatihan",
            initialdir=self.repo.folder / "pelatihan",
            filetypes=[("Bobot YOLO", "*.pt")],
        )

        if not model_path:
            return

        confidence = simpledialog.askfloat(
            "Ambang prediksi",
            "Ambang confidence antara 0,01 dan 0,99:",
            initialvalue=0.25,
            minvalue=0.01,
            maxvalue=0.99,
            parent=self.window,
        )

        if confidence is None:
            return

        gambar = self.gambar.copy()

        self.tugas_otomatis = TugasLatar(
            self.window,
            "Membuat usulan kotak bercak",
            lambda: ModelAnotasi().usulkan(
                model_path,
                gambar,
                confidence,
            ),
            self.terima_usulan,
        )

    def terima_usulan(self, kotak):
        self.kotak = kotak
        self.status.set("draf")
        self.kotor = True
        self.gambar_ulang()

        messagebox.showinfo(
            "Usulan siap diperiksa",
            f"Model mengusulkan {len(kotak)} kotak.\n\n"
            "Periksa label dan batas kotak, hapus "
            "deteksi yang salah, serta tambahkan "
            "bercak yang terlewat.\n\n"
            "Setelah lengkap, pilih status selesai "
            "dan klik Simpan.\n"
            "Hasil tanpa kotak tetap perlu diperiksa.",
            parent=self.window,
        )

    def tutup(self):
        if TugasLatar.cegah_tutup(self.window):
            return

        if self.boleh_pindah():
            self.window.destroy()