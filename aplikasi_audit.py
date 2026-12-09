import csv
import json
import platform
import queue
import sqlite3
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from collections import Counter
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageOps, ImageTk
from auditor_dataset import AuditorDataset
from riwayat_tinjauan import RiwayatTinjauan
from pembagi_dataset import PembagiDataset
from selektor_dataset import SelektorDataset
from jendela_anotasi import JendelaAnotasi
from pengekspor_dataset import PengeksporDataset
from tkinter import simpledialog
from ringkasan_anotasi import RingkasanAnotasi
from anotasi_massal import AnotasiMassal
from jendela_deteksi import JendelaDeteksi
from evaluasi_model import EvaluasiModel

from dataset_model_awal import DatasetModelAwal
from model_anotasi import ModelAnotasi
from tugas_latar import TugasLatar
from dialog_seleksi import STATE, baca_state, dialog, simpan
from konfigurasi import DATABASE, DATASET_DIR, KELAS, KOLOM_AUDIT, KOLOM_SPLIT, STATUS_AUDIT, ERROR_GAMBAR

class AplikasiAudit:
    def __init__(self, window):
        self.window = window
        self.window.title("Sistem Deteksi Penyakit Daun Jagung — YOLOv8")
        self.window.geometry("1080x710")
        self.window.minsize(850, 550)

        self.root = DATASET_DIR
        self.riwayat = RiwayatTinjauan(DATABASE)
        self.pesan = queue.Queue()
        self.sibuk = False

        self.hasil = []
        self.pasangan = []
        self.detail = {}

        self.folder_kelas = {}
        self.combo_kelas = {}
        self.filter_status = tk.StringVar(value="Semua file")
        self.ringkasan = tk.StringVar()

        self.buat_tampilan()
        self.muat_dataset()
        self.window.protocol("WM_DELETE_WINDOW", self.tutup_aplikasi)

    def usulkan_anotasi_massal(self):
        if TugasLatar.cegah_tutup(self.window):
            return

        if self.sibuk:
            messagebox.showinfo(
                "Proses berlangsung",
                "Tunggu sampai audit atau ekspor selesai.",
                parent=self.window,
            )
            return

        folder = filedialog.askdirectory(
            parent=self.window,
            title="Pilih folder hasil Ekspor untuk Anotasi",
            initialdir=self.root.parent,
        )

        if not folder:
            return

        model_path = filedialog.askopenfilename(
            parent=self.window,
            title="Pilih best.pt hasil Latih Model Awal",
            initialdir=Path(folder) / "pelatihan",
            filetypes=[("Bobot YOLO", "*.pt")],
        )

        if not model_path:
            return

        batas = simpledialog.askinteger(
            "Jumlah gambar",
            "Maksimum gambar train yang diproses kali ini:",
            initialvalue=50,
            minvalue=1,
            maxvalue=2000,
            parent=self.window,
        )

        if batas is None:
            return

        confidence = simpledialog.askfloat(
            "Ambang prediksi",
            "Confidence antara 0,01 dan 0,99:",
            initialvalue=0.25,
            minvalue=0.01,
            maxvalue=0.99,
            parent=self.window,
        )

        if confidence is None:
            return

        self.tugas_massal = TugasLatar(
            self.window,
            "Membuat usulan anotasi gambar train",
            lambda: AnotasiMassal(folder).jalankan(
                model_path,
                confidence,
                batas,
            ),
            self.anotasi_massal_selesai,
        )

    def anotasi_massal_selesai(self, laporan):
        if laporan["kandidat"] == 0:
            messagebox.showinfo(
                "Tidak ada kandidat",
                "Tidak ditemukan gambar train tanpa file anotasi.\n"
                "Periksa draf yang sudah ada melalui Buka Anotasi.",
                parent=self.window,
            )
            return

        pesan = (
            f"Kandidat sebelum proses: {laporan['kandidat']}\n"
            f"Draf tersimpan: {laporan['tersimpan']}\n"
            f"Draf tanpa kotak: {laporan['tanpa_kotak']}\n"
            f"Dilewati karena sudah ada anotasi: "
            f"{laporan['dilewati']}\n"
            f"Gagal dibaca/disimpan: {len(laporan['gagal'])}\n\n"
            "Buka Anotasi untuk memeriksa hasil.\n"
            "Perbaiki kotak dan label sebelum memilih selesai.\n"
            "Draf tanpa kotak tetap harus diperiksa."
        )

        if laporan["gagal"]:
            detail = "\n".join(laporan["gagal"])
            print(detail, flush=True)

            pesan += (
                "\n\nContoh kesalahan:\n"
                + "\n".join(laporan["gagal"][:3])
                + "\nDetail lengkap tersedia di Terminal."
            )

        if laporan["dihentikan"]:
            pesan += (
                "\n\nProses berhenti lebih awal:\n"
                + laporan["dihentikan"]
                + "\nDraf yang sudah tersimpan tetap tersedia."
            )

        if laporan["gagal"] or laporan["dihentikan"]:
            messagebox.showwarning(
                "Hasil usulan anotasi",
                pesan,
                parent=self.window,
            )
        else:
            messagebox.showinfo(
                "Usulan anotasi selesai",
                pesan,
                parent=self.window,
            )

    def buat_tampilan(self):
        judul = "Sistem Deteksi Penyakit Daun Jagung — YOLOv8"

        self.window.title(judul)

        tab = ttk.Notebook(self.window)
        tab.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10,
        )

        # TAB DATASET
        utama = ttk.Frame(tab, padding=12)
        tab.add(utama, text="Dataset")

        self.riwayat_model = tk.StringVar(
            value="Belum ada pelatihan pada sesi ini."
        )

        self.info_uji = tk.StringVar(
            value="Belum ada evaluasi pada sesi ini."
        )

        # TAB ANOTASI, PELATIHAN, DAN PENGUJIAN
        for nama, tindakan, info in (
            (
                "Anotasi",
                [
                    ("Buka Anotasi", self.buka_anotasi),
                    (
                        "Progres Anotasi",
                        self.lihat_progres_anotasi,
                    ),
                    (
                        "Usulkan Banyak Gambar",
                        self.usulkan_anotasi_massal,
                    ),
                ],
                None,
            ),
            (
                "Pelatihan",
                [
                    (
                        "Latih Model YOLOv8",
                        self.latih_model_awal,
                    ),
                ],
                self.riwayat_model,
            ),
            (
                "Pengujian",
                [
                    (
                        "Deteksi Gambar",
                        self.buka_deteksi,
                    ),
                    (
                        "Evaluasi Data Test",
                        self.evaluasi_data_test,
                    ),
                ],
                self.info_uji,
            ),
        ):
            halaman = ttk.Frame(tab, padding=18)
            tab.add(halaman, text=nama)

            for teks, fungsi in tindakan:
                ttk.Button(
                    halaman,
                    text=teks,
                    command=fungsi,
                ).pack(
                    anchor="w",
                    pady=5,
                )

            if info is not None:
                ttk.Label(
                    halaman,
                    textvariable=info,
                    wraplength=740,
                    justify="left",
                ).pack(
                    anchor="w",
                    pady=12,
                )

        bar_folder = ttk.Frame(utama)
        bar_folder.pack(fill="x", pady=(10, 5))

        self.btn_muat = ttk.Button(
            bar_folder,
            text="Muat Ulang Dataset",
            command=self.muat_dataset,
        )
        self.btn_muat.pack(side="left")

        ttk.Label(
            bar_folder,
            text=str(self.root),
        ).pack(side="left", padx=10)

        panel_kelas = ttk.LabelFrame(
            utama,
            text="Pemetaan folder kelas",
            padding=8,
        )
        panel_kelas.pack(fill="x", pady=6)

        for kolom, kelas in enumerate(KELAS):
            panel_kelas.columnconfigure(kolom, weight=1)

            ttk.Label(
                panel_kelas,
                text=kelas,
            ).grid(
                row=0,
                column=kolom,
                padx=4,
                sticky="w",
            )

            var = tk.StringVar()

            combo = ttk.Combobox(
                panel_kelas,
                textvariable=var,
                state="readonly",
                width=16,
            )
            combo.grid(
                row=1,
                column=kolom,
                padx=4,
                sticky="ew",
            )
            combo.bind(
                "<<ComboboxSelected>>",
                self.pemetaan_berubah,
            )

            self.folder_kelas[kelas] = var
            self.combo_kelas[kelas] = combo

        aksi = ttk.Frame(utama)
        aksi.pack(fill="x", pady=6)

        self.btn_audit = ttk.Button(
            aksi,
            text="Mulai Audit",
            command=self.mulai_audit,
        )

        self.btn_mirip = ttk.Button(
            aksi,
            text="Lihat Foto Mirip",
            command=self.lihat_foto_mirip,
        )

        self.btn_csv = ttk.Button(
            aksi,
            text="Ekspor CSV Audit",
            command=self.ekspor_audit,
        )

        self.btn_anotasi = ttk.Button(
            aksi,
            text="Siapkan Dataset",
            command=self.ekspor_untuk_anotasi,
            state="disabled",
        )

        for tombol in (
            self.btn_audit,
            self.btn_mirip,
            self.btn_anotasi,
            self.btn_csv,
        ):
            tombol.pack(
                side="left",
                padx=(0, 6),
            )
        self.progres = ttk.Progressbar(
            utama,
            mode="determinate",
        )
        self.progres.pack(fill="x", pady=5)

        ttk.Label(
            utama,
            textvariable=self.ringkasan,
            justify="left",
            wraplength=960,
        ).pack(anchor="w", pady=5)

        bar_filter = ttk.Frame(utama)
        bar_filter.pack(fill="x", pady=5)

        ttk.Label(
            bar_filter,
            text="Tampilkan",
        ).pack(side="left")

        pilihan = ttk.Combobox(
            bar_filter,
            textvariable=self.filter_status,
            values=STATUS_AUDIT,
            state="readonly",
            width=18,
        )
        pilihan.pack(side="left", padx=6)
        pilihan.bind(
            "<<ComboboxSelected>>",
            self.tampilkan_tabel,
        )

        area = ttk.Frame(utama)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)

        self.tabel = ttk.Treeview(
            area,
            columns=("grup", "status", "kelas", "file"),
            show="headings",
            selectmode="browse",
        )

        for nama, lebar in (
            ("grup", 75),
            ("status", 145),
            ("kelas", 145),
            ("file", 420),
        ):
            self.tabel.heading(
                nama,
                text=nama.capitalize(),
            )
            self.tabel.column(
                nama,
                width=lebar,
                stretch=(nama == "file"),
            )

        scroll = ttk.Scrollbar(
            area,
            orient="vertical",
            command=self.tabel.yview,
        )

        self.tabel.configure(
            yscrollcommand=scroll.set,
        )
        self.tabel.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        scroll.grid(
            row=0,
            column=1,
            sticky="ns",
        )

        self.tabel.bind(
            "<Double-1>",
            self.buka_pratinjau,
        )

        ttk.Label(
            utama,
            text="Klik dua kali pada baris untuk melihat gambar.",
        ).pack(anchor="w", pady=(5, 0))

    def latih_model_awal(self):
        if self.sibuk:
            return

        folder = filedialog.askdirectory(
            parent=self.window,
            title="Pilih folder dataset yang sudah dianotasi",
            initialdir=self.root.parent,
        )

        if not folder:
            return

        self.tugas_model = TugasLatar(
            self.window,
            "Menyiapkan dataset pelatihan",
            lambda: DatasetModelAwal(folder).buat(),
            self.konfirmasi_pelatihan,
        )

    def konfirmasi_pelatihan(self, hasil):
        yaml_path, ringkasan = hasil

        lanjut = messagebox.askyesno(
            "Dataset awal siap",
            f"{ringkasan}\n\n"
            f"Konfigurasi:\n{yaml_path}\n\n"
            "Mulai pelatihan model awal?",
            parent=self.window,
        )

        if not lanjut:
            return

        epochs = simpledialog.askinteger(
            "Jumlah epoch",
            "Masukkan maksimum epoch pelatihan:",
            initialvalue=50,
            minvalue=1,
            maxvalue=500,
            parent=self.window,
        )

        if epochs is None:
            return

        self.tugas_model = TugasLatar(
            self.window,
            "Melatih YOLOv8n",
            lambda: ModelAnotasi().latih(
                yaml_path,
                epochs,
            ),
            self.pelatihan_selesai,
        )

    def pelatihan_selesai(self, model_path):
        self.riwayat_model.set(
            "Pelatihan berhasil diselesaikan.\n\n"
            "Model YOLOv8n terakhir\n"
            f"{model_path}"
        )

        messagebox.showinfo(
            "Pelatihan selesai",
            "Model berhasil dilatih.\n\n"
            f"Lokasi best.pt:\n{model_path}",
            parent=self.window,
        )

    def kosongkan_hasil(self):
        self.hasil = []
        self.pasangan = []
        self.detail = {}
        self.tabel.delete(*self.tabel.get_children())
        self.progres.stop()
        self.progres.configure(mode="determinate", value=0)

        for tombol in (
            self.btn_mirip,
            self.btn_csv,
 
            self.btn_anotasi,
        ):
            tombol.configure(state="disabled")

    def muat_dataset(self):
        if self.sibuk:
            return

        self.kosongkan_hasil()
        self.btn_audit.configure(state="disabled")

        for kelas, combo in self.combo_kelas.items():
            self.folder_kelas[kelas].set("")
            combo.configure(values=(), state="disabled")

        try:
            folders = sorted(
                p.name for p in self.root.iterdir()
                if p.is_dir() and not p.name.startswith(".")
            )
        except OSError as error:
            self.ringkasan.set(f"Folder dataset gagal dibuka: {error}")
            return

        if len(folders) < len(KELAS):
            self.ringkasan.set(
                "Folder dataset perlu berisi empat subfolder kelas. "
                "Setelah lengkap, klik Muat Ulang Dataset."
            )
            return

        for kelas, kata_kunci in KELAS.items():
            combo = self.combo_kelas[kelas]
            combo.configure(values=folders, state="readonly")

            cocok = [
                nama for nama in folders
                if any(kata in nama.lower() for kata in kata_kunci)
            ]
            if len(cocok) == 1:
                self.folder_kelas[kelas].set(cocok[0])

        self.btn_audit.configure(state="normal")
        self.ringkasan.set(
            "Dataset ditemukan. Periksa pemetaan kelas dan klik Mulai Audit."
        )

    def pemetaan_berubah(self, event=None):
        self.kosongkan_hasil()
        self.ringkasan.set("Pemetaan berubah. Jalankan audit kembali.")

    def mulai_audit(self):
        if self.sibuk:
            return

        pilihan = {
            kelas: var.get() for kelas, var in self.folder_kelas.items()
        }

        if "" in pilihan.values() or len(set(pilihan.values())) != len(KELAS):
            messagebox.showwarning(
                "Periksa pemetaan",
                "Pilih satu folder berbeda untuk setiap kelas.",
                parent=self.window,
            )
            return

        self.kosongkan_hasil()
        self.sibuk = True
        self.btn_muat.configure(state="disabled")
        self.btn_audit.configure(state="disabled")

        for combo in self.combo_kelas.values():
            combo.configure(state="disabled")

        self.ringkasan.set("Mencari gambar…")

        auditor = AuditorDataset(self.root, pilihan)
        threading.Thread(
            target=auditor.jalankan,
            args=(self.pesan.put,),
            daemon=True,
        ).start()

        self.window.after(80, self.baca_pesan)

    def baca_pesan(self):
        while True:
            try:
                jenis, isi = self.pesan.get_nowait()
            except queue.Empty:
                break

            if jenis == "progres":
                selesai, total = isi
                self.progres.configure(maximum=max(1, total), value=selesai)
                self.ringkasan.set(f"Memeriksa {selesai} dari {total} gambar…")

            elif jenis == "tahap":
                if str(self.progres["mode"]) != "indeterminate":
                    self.progres.configure(mode="indeterminate")
                    self.progres.start(15)
                self.ringkasan.set(isi)

            elif jenis == "selesai":
                self.hasil, self.pasangan, self.detail = isi
                self.akhiri_audit()
                self.progres.configure(maximum=1, value=1)
                self.tampilkan_ringkasan()
                self.tampilkan_tabel()

                if self.hasil:
                    self.btn_csv.configure(state="normal")
                    self.btn_pilih.configure(state="normal")
                    self.btn_split.configure(state="normal")
                    self.btn_anotasi.configure(state="normal")
                if self.pasangan:
                    self.btn_mirip.configure(state="normal")

            elif jenis == "error":
                self.akhiri_audit()
                self.ringkasan.set("Audit terhenti.")
                messagebox.showerror("Audit gagal", isi, parent=self.window)

        if self.sibuk:
            self.window.after(80, self.baca_pesan)

    def akhiri_audit(self):
        self.sibuk = False
        self.progres.stop()
        self.progres.configure(mode="determinate")
        self.btn_muat.configure(state="normal")
        self.btn_audit.configure(state="normal")

        for combo in self.combo_kelas.values():
            combo.configure(state="readonly")

    def tampilkan_ringkasan(self):
        if not self.hasil:
            self.ringkasan.set("Tidak ditemukan gambar pada folder yang dipilih.")
            return

        per_kelas = Counter(r["kelas"] for r in self.hasil)
        konflik = {
            r["grup"] for r in self.hasil if r["status"] == "Konflik label"
        }
        duplikat = {
            r["grup"] for r in self.hasil if r["status"] == "Duplikat identik"
        }
        gagal = sum(r["status"] == "Gagal dibaca" for r in self.hasil)

        self.ringkasan.set(
            f"{len(self.hasil)} file   |   "
            f"{len(konflik)} grup identik lintas kelas   |   "
            f"{len(duplikat)} grup identik dalam kelas   |   "
            f"{gagal} gagal dibaca\n"
            + "   |   ".join(f"{k}: {per_kelas[k]}" for k in KELAS)
            + f"\nKandidat mirip secara visual: {len(self.pasangan)} pasangan."
        )

    def tampilkan_tabel(self, event=None):
        self.tabel.delete(*self.tabel.get_children())
        pilihan = self.filter_status.get()
        urutan = {nama: i for i, nama in enumerate(STATUS_AUDIT)}

        indeks = sorted(
            range(len(self.hasil)),
            key=lambda i: (
                urutan[self.hasil[i]["status"]],
                self.hasil[i]["grup"],
                self.hasil[i]["file"],
            ),
        )

        for i in indeks:
            baris = self.hasil[i]
            if pilihan != "Semua file" and baris["status"] != pilihan:
                continue

            self.tabel.insert(
                "", "end", iid=str(i),
                values=(
                    baris["grup"], baris["status"],
                    baris["kelas"], baris["file"],
                ),
            )

    @staticmethod
    def tampilkan_gambar(label, path, ukuran):
        try:
            with Image.open(path) as asli:
                gambar = ImageOps.exif_transpose(asli).convert("RGB")
                gambar.thumbnail(ukuran, Image.Resampling.LANCZOS)
                foto = ImageTk.PhotoImage(gambar, master=label)

            label.configure(image=foto, text="")
            label.image = foto

        except ERROR_GAMBAR as error:
            label.configure(image="", text=f"Gagal membuka gambar:\n{error}")
            label.image = None

    def buka_pratinjau(self, event):
        item = self.tabel.identify_row(event.y)
        if not item:
            return

        baris = self.hasil[int(item)]
        path = self.root / baris["file"]

        panel = tk.Toplevel(self.window)
        panel.title(f"Pratinjau — {baris['status']}")

        ttk.Label(
            panel, text=f"{baris['kelas']}   |   {baris['file']}",
            padding=8, wraplength=600,
        ).pack(anchor="w")

        label = ttk.Label(panel, anchor="center")
        label.pack(padx=8, pady=5)
        self.tampilkan_gambar(label, path, (560, 330))

        if baris["grup"]:
            daftar = tk.Text(panel, height=5, width=70, wrap="word")
            daftar.pack(fill="both", padx=8, pady=5)

            for anggota in self.hasil:
                if anggota["grup"] == baris["grup"]:
                    daftar.insert(
                        "end", f"{anggota['kelas']} — {anggota['file']}\n"
                    )

            daftar.configure(state="disabled")

        if platform.system() == "Darwin":
            ttk.Button(
                panel, text="Tampilkan di Finder",
                command=lambda: subprocess.Popen(["open", "-R", str(path)]),
            ).pack(pady=6)

    def baca_keputusan(self):
        try:
            state = baca_state()
            nilai = {"sama": "Foto sama", "berbeda": "Foto berbeda", "ragu": "Ragu"}
            keputusan = {}
            for _, a, b in self.pasangan:
                k = "|".join(sorted((a["piksel"], b["piksel"])))
                lama = state["pasangan"].get(k)
                if lama in nilai:
                    keputusan[self.riwayat.kunci(a, b)] = nilai[lama]
            keputusan.update(self.riwayat.baca(self.pasangan))
            return keputusan
        except (sqlite3.Error, OSError, ValueError, KeyError) as error:
            messagebox.showerror(
                "Riwayat gagal dibuka", str(error), parent=self.window
            )
            return None

    def lihat_foto_mirip(self):
        if not self.pasangan:
            return

        keputusan = self.baca_keputusan()
        if keputusan is None:
            return

        pasangan = self.pasangan
        kunci = [self.riwayat.kunci(a, b) for _, a, b in pasangan]
        posisi = next(
            (i for i, identitas in enumerate(kunci)
             if identitas not in keputusan),
            0,
        )

        panel = tk.Toplevel(self.window)
        panel.title("Verifikasi Foto Mirip")
        panel.transient(self.window)
        panel.grab_set()

        judul = ttk.Label(panel, font=("Helvetica", 15, "bold"), padding=6)
        judul.pack()

        detail = ttk.Label(panel, padding=3)
        detail.pack()

        status = ttk.Label(panel, padding=3)
        status.pack()

        area = ttk.Frame(panel, padding=6)
        area.pack(fill="both", expand=True)

        gambar_gui = []
        nama_gui = []

        for kolom in range(2):
            area.columnconfigure(kolom, weight=1)

            label = ttk.Label(area, anchor="center")
            label.grid(row=0, column=kolom, padx=6, pady=3)
            gambar_gui.append(label)

            nama = ttk.Label(area, wraplength=320, justify="center")
            nama.grid(row=1, column=kolom, padx=6, pady=3)
            nama_gui.append(nama)

        aksi = ttk.LabelFrame(panel, text="Keputusan pasangan", padding=6)
        aksi.pack(pady=4)

        navigasi = ttk.Frame(panel, padding=6)
        navigasi.pack()

        def tampilkan():
            jarak, kiri, kanan = pasangan[posisi]
            identitas = kunci[posisi]
            sudah = sum(k in keputusan for k in kunci)
            ragu = sum(keputusan.get(k) == "Ragu" for k in kunci)

            judul.configure(
                text=f"Pasangan {posisi + 1} dari {len(pasangan)}"
                     f"   |   Jarak dHash: {jarak}/64"
            )
            detail.configure(text=self.detail[identitas])
            status.configure(
                text=f"Keputusan: {keputusan.get(identitas, 'Belum diperiksa')}"
                     f"   |   Sudah dinilai: {sudah}/{len(pasangan)}"
                     f"   |   Ragu: {ragu}"
            )

            for i, baris in enumerate((kiri, kanan)):
                nama_gui[i].configure(text=f"{baris['kelas']}\n{baris['file']}")
                self.tampilkan_gambar(
                    gambar_gui[i], self.root / baris["file"], (320, 320)
                )

            sebelumnya.configure(state="normal" if posisi > 0 else "disabled")
            berikutnya.configure(
                state="normal" if posisi + 1 < len(pasangan) else "disabled"
            )

        def simpan(pilihan):
            _, kiri, kanan = pasangan[posisi]

            try:
                self.riwayat.simpan(kiri, kanan, pilihan)
            except (sqlite3.Error, OSError, ValueError, KeyError) as error:
                messagebox.showerror(
                    "Gagal menyimpan keputusan", str(error), parent=panel
                )
                return

            keputusan[kunci[posisi]] = pilihan
            tampilkan()

        def geser(langkah):
            nonlocal posisi
            tujuan = posisi + langkah
            if 0 <= tujuan < len(pasangan):
                posisi = tujuan
                tampilkan()

        for nilai in ("Foto sama", "Foto berbeda", "Ragu"):
            ttk.Button(
                aksi, text=nilai, command=lambda pilihan=nilai: simpan(pilihan)
            ).pack(side="left", padx=4)

        sebelumnya = ttk.Button(
            navigasi, text="Sebelumnya", command=lambda: geser(-1)
        )
        sebelumnya.pack(side="left", padx=4)

        berikutnya = ttk.Button(
            navigasi, text="Berikutnya", command=lambda: geser(1)
        )
        berikutnya.pack(side="left", padx=4)

        ttk.Button(
            navigasi, text="Tutup", command=panel.destroy
        ).pack(side="left", padx=4)

        panel.bind("<Left>", lambda event: geser(-1))
        panel.bind("<Right>", lambda event: geser(1))
        tampilkan()

    def simpan_csv(self, nama, kolom, rows):
        tujuan = filedialog.asksaveasfilename(
            parent=self.window,
            title="Simpan laporan CSV",
            initialfile=nama,
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
        )
        if not tujuan:
            return None

        try:
            def tulis(file):
                file.write("\ufeff")
                writer = csv.DictWriter(file, fieldnames=kolom, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
            simpan(Path(tujuan), tulis)
        except OSError as error:
            messagebox.showerror("Ekspor gagal", str(error), parent=self.window)
            return None

        return tujuan

    def ekspor_audit(self):
        if not self.hasil:
            return

        tujuan = self.simpan_csv(
            "audit_dataset_jagung.csv", KOLOM_AUDIT, self.hasil
        )
        if tujuan:
            messagebox.showinfo(
                "Ekspor selesai", f"Laporan tersimpan di:\n{tujuan}",
                parent=self.window,
            )

    def siapkan_pilihan(self):
        keputusan = self.baca_keputusan()
        if keputusan is None:
            return None
        try:
            state = baca_state()
            selektor = SelektorDataset.dari_audit(self.hasil)
            file_ke_piksel = {r["sha256"]: r["piksel"] for r in self.hasil if r["sha256"]}
            nilai = {"Foto sama": "sama", "Foto berbeda": "berbeda", "Ragu": "ragu"}
            pasangan = {tuple(k.split("|")): v for k, v in state["pasangan"].items()}
            for (a, b), status in keputusan.items():
                if a in file_ke_piksel and b in file_ke_piksel:
                    k = tuple(sorted((file_ke_piksel[a], file_ke_piksel[b])))
                    pasangan[k] = nilai[status]
            for _, a, b in self.pasangan:
                if a["kelas"] != b["kelas"] and a["piksel"] != b["piksel"]:
                    k = tuple(sorted((a["piksel"], b["piksel"])))
                    pasangan.setdefault(k, "ragu")
            folder = {v.get(): k for k, v in self.folder_kelas.items()}
            def pilihan():
                label = {k: folder.get(v, v) for k, v in state["label"].items()}
                return selektor.pilih(pasangan, label)
            hasil, konflik, _ = pilihan()
            disisihkan = set(state.get("grup_disisihkan", []))
            tertunda = [(k, a) for k, a in konflik if k not in disisihkan]

            for indeks, (kunci, anggota) in enumerate(tertunda):
                contoh = {kelas: rel for kelas, rel, _ in anggota}
                opsi = [(f"Label benar: {k}", k) for k in sorted(contoh)]
                opsi.extend([
                    ("Sisihkan grup ini", "__sisihkan__"),
                    ("Sisihkan semua konflik tersisa", "__sisihkan_sisa__"),
                    ("Tunda peninjauan", "selesai"),
                ])

                nilai_dialog = dialog(
                    self.window,
                    "Tinjau konflik label",
                    list(contoh.values()),
                    opsi,
                    self.root,
                )

                if nilai_dialog == "selesai":
                    break

                if nilai_dialog == "__sisihkan_sisa__":
                    disisihkan.update(k for k, _ in tertunda[indeks:])
                elif nilai_dialog == "__sisihkan__":
                    disisihkan.add(kunci)
                else:
                    state["label"][kunci] = self.folder_kelas[nilai_dialog].get()

                state["grup_disisihkan"] = sorted(disisihkan)
                simpan(STATE, lambda f: json.dump(state, f, indent=2))

                if nilai_dialog == "__sisihkan_sisa__":
                    break

            hasil, _, tinjau = pilihan()
        except (ValueError, KeyError, OSError) as error:
            messagebox.showerror("Seleksi gagal", str(error), parent=self.window)
            return None
        ringkasan = "   |   ".join(f"{k}: {len(v)}/500" for k, v in hasil.items())
        self.ringkasan.set(ringkasan + f"   |   Pasangan seleksi tertunda: {len(tinjau)}")
        return hasil

    def seleksi(self):
        hasil = self.siapkan_pilihan()
        if hasil is not None:
            rows = [{"kelas": k, "file": f} for k, files in hasil.items() for f in files]
            self.simpan_csv("dataset_terpilih.csv", ("kelas", "file"), rows)

    def ekspor_split(self):
        hasil = self.siapkan_pilihan()
        if hasil is None:
            return
        try:
            manifest = PembagiDataset().susun(hasil)
        except ValueError as error:
            messagebox.showwarning("Kuota belum lengkap", str(error), parent=self.window)
            return
        tujuan = self.simpan_csv("split_dataset_jagung.csv", KOLOM_SPLIT, manifest)
        if tujuan:
            messagebox.showinfo("Split selesai", f"1.400 latih, 400 validasi, 200 uji.\n{tujuan}",
                                parent=self.window)

    def tutup_aplikasi(self):
        if TugasLatar.cegah_tutup(self.window):
            return

        if self.sibuk:
            messagebox.showinfo(
                "Proses berlangsung",
                "Tunggu sampai audit atau ekspor selesai.",
                parent=self.window,
            )
            return

        self.window.destroy()

    def ekspor_untuk_anotasi(self):
        if self.sibuk or not self.hasil:
            return

        pilihan = self.siapkan_pilihan()

        if pilihan is None:
            return

        try:
            manifest = PembagiDataset(seed=42).susun(pilihan)
        except ValueError as error:
            messagebox.showwarning(
                "Kuota belum lengkap",
                str(error),
                parent=self.window,
            )
            return

        tujuan = filedialog.asksaveasfilename(
            parent=self.window,
            title="Tentukan nama folder ekspor baru",
            initialdir=self.root.parent,
            initialfile="dataset_anotasi",
        )

        if not tujuan:
            return

        exporter = PengeksporDataset(
            folder_dataset=self.root,
            manifest=manifest,
            hasil_audit=self.hasil,
        )

        self.sibuk = True

        for tombol in (
            self.btn_muat,
            self.btn_audit,
            self.btn_mirip,
            self.btn_csv,

            self.btn_anotasi,
        ):
            tombol.configure(state="disabled")

        for combo in self.combo_kelas.values():
            combo.configure(state="disabled")

        self.progres.stop()
        self.progres.configure(
            mode="determinate",
            maximum=len(manifest),
            value=0,
        )

        self.ringkasan.set(
            "Memeriksa pilihan dan menyiapkan ekspor gambar…"
        )

        pesan_ekspor = queue.Queue()

        threading.Thread(
            target=self.proses_ekspor_anotasi,
            args=(exporter, tujuan, pesan_ekspor),
            daemon=True,
        ).start()

        self.window.after(
            100,
            lambda: self.baca_pesan_ekspor(pesan_ekspor),
        )

    def proses_ekspor_anotasi(
        self, exporter, tujuan, pesan_ekspor
    ):
        def progres(selesai, total):
            if selesai % 20 == 0 or selesai == total:
                pesan_ekspor.put(
                    ("progres", (selesai, total))
                )

        try:
            hasil = exporter.ekspor(tujuan, progres)
            pesan_ekspor.put(("selesai", hasil))
        except Exception as error:
            pesan_ekspor.put(("error", str(error)))

    def baca_pesan_ekspor(self, pesan_ekspor):
        while True:
            try:
                jenis, isi = pesan_ekspor.get_nowait()
            except queue.Empty:
                break

            if jenis == "progres":
                selesai, total = isi

                self.progres.configure(
                    maximum=total,
                    value=selesai,
                )

                self.ringkasan.set(
                    f"Mengekspor {selesai} dari {total} gambar…"
                )

            elif jenis == "selesai":
                self.akhiri_ekspor_anotasi()

                lokasi, jumlah = isi

                self.ringkasan.set(
                    "Ekspor selesai. "
                    f"Latih {jumlah['train']}, "
                    f"validasi {jumlah['val']}, "
                    f"uji {jumlah['test']}."
                )

                messagebox.showinfo(
                    "Ekspor untuk anotasi selesai",
                    f"Latih: {jumlah['train']} gambar\n"
                    f"Validasi: {jumlah['val']} gambar\n"
                    f"Uji: {jumlah['test']} gambar\n\n"
                    f"Lokasi:\n{lokasi}\n\n"
                    "Daftar pekerjaan tersedia di "
                    "daftar_anotasi.csv.",
                    parent=self.window,
                )
                return

            elif jenis == "error":
                self.akhiri_ekspor_anotasi()

                self.ringkasan.set(
                    "Ekspor gagal. Periksa pesan kesalahan."
                )

                messagebox.showerror(
                    "Ekspor gagal",
                    isi,
                    parent=self.window,
                )
                return

        self.window.after(
            100,
            lambda: self.baca_pesan_ekspor(pesan_ekspor),
        )

    def akhiri_ekspor_anotasi(self):
        self.akhiri_audit()

        for tombol in (
            self.btn_csv,
            self.btn_anotasi,
        ):
            tombol.configure(state="normal")

        self.btn_mirip.configure(
            state="normal" if self.pasangan else "disabled"
        )
    def buka_anotasi(self):
        if self.sibuk:
            messagebox.showinfo(
                "Proses berlangsung",
                "Tunggu sampai proses saat ini selesai.",
                parent=self.window,
            )
            return

        folder = filedialog.askdirectory(
            parent=self.window,
            title="Pilih folder hasil ekspor untuk anotasi",
            initialdir=self.root.parent,
        )

        if not folder:
            return

        try:
            self.jendela_anotasi = JendelaAnotasi(
                self.window,
                folder,
            )
        except (OSError, ValueError, KeyError) as error:
            messagebox.showerror(
                "Gagal membuka anotasi",
                str(error),
                parent=self.window,
            )
    def lihat_progres_anotasi(self):
        if TugasLatar.cegah_tutup(self.window):
            return

        if self.sibuk:
            messagebox.showinfo(
                "Proses berlangsung",
                "Tunggu sampai audit atau ekspor selesai.",
                parent=self.window,
            )
            return

        folder = filedialog.askdirectory(
            parent=self.window,
            title="Pilih folder hasil Ekspor untuk Anotasi",
            initialdir=self.root.parent,
        )

        if not folder:
            return

        self.tugas_ringkasan = TugasLatar(
            self.window,
            "Memeriksa progres anotasi",
            lambda: RingkasanAnotasi(folder).hitung(),
            self.tampilkan_progres_anotasi,
        )

    def tampilkan_progres_anotasi(self, hasil):
        panel = tk.Toplevel(self.window)
        panel.title("Progres Anotasi Dataset")
        panel.geometry("1080x650")
        panel.minsize(800, 500)
        panel.transient(self.window)

        utama = ttk.Frame(panel, padding=12)
        utama.pack(fill="both", expand=True)

        ttk.Label(
            utama,
            text="Progres Anotasi Dataset",
            font=("Helvetica", 17, "bold"),
        ).pack(anchor="w")

        ttk.Label(
            utama,
            text=hasil["folder"],
            wraplength=950,
        ).pack(anchor="w", pady=(4, 8))

        status = hasil["status"]
        total = hasil["jumlah"]
        ditinjau = status["selesai"] + status["negatif"]
        persen = 100 * ditinjau / total if total else 0

        ttk.Label(
            utama,
            text=(
                f"Total: {total} gambar | "
                f"Ditinjau dan valid: {ditinjau} "
                f"({persen:.1f}%)\n"
                f"Belum: {status['belum']} | "
                f"Draf: {status['draf']} | "
                f"Bermasalah: {status['bermasalah']}"
            ),
        ).pack(anchor="w", pady=(0, 8))

        area = ttk.Frame(utama)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)

        kolom = (
            "bagian",
            "kategori",
            "total",
            "belum",
            "draf",
            "selesai",
            "negatif",
            "bermasalah",
            "progres",
        )

        tabel = ttk.Treeview(
            area,
            columns=kolom,
            show="headings",
            height=12,
        )

        for nama in kolom:
            tabel.heading(nama, text=nama.capitalize())
            tabel.column(
                nama,
                width=160 if nama == "kategori" else 90,
                minwidth=65,
                anchor="w" if nama == "kategori" else "center",
            )

        vertikal = ttk.Scrollbar(
            area,
            orient="vertical",
            command=tabel.yview,
        )
        horizontal = ttk.Scrollbar(
            area,
            orient="horizontal",
            command=tabel.xview,
        )

        tabel.configure(
            yscrollcommand=vertikal.set,
            xscrollcommand=horizontal.set,
        )

        tabel.grid(row=0, column=0, sticky="nsew")
        vertikal.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")

        for baris in hasil["tabel"]:
            tabel.insert("", "end", values=baris)

        ttk.Label(
            utama,
            text=(
                "Kategori menunjukkan kategori sumber gambar. "
                "Progres = (selesai + negatif) / total gambar.\n"
                "Ringkasan membaca anotasi yang sudah disimpan. "
                "Validasi otomatis tidak menilai ketepatan visual kotak."
            ),
            wraplength=950,
            justify="left",
        ).pack(anchor="w", pady=10)

        if hasil["masalah"]:
            ttk.Label(
                utama,
                text="Detail gambar atau anotasi bermasalah",
            ).pack(anchor="w")

            area_detail = ttk.Frame(utama)
            area_detail.pack(fill="both", expand=True)

            detail = tk.Text(
                area_detail,
                height=6,
                wrap="word",
            )
            scroll_detail = ttk.Scrollbar(
                area_detail,
                orient="vertical",
                command=detail.yview,
            )
            detail.configure(
                yscrollcommand=scroll_detail.set,
            )

            detail.pack(side="left", fill="both", expand=True)
            scroll_detail.pack(side="right", fill="y")

            detail.insert(
                "1.0",
                "\n\n".join(hasil["masalah"]),
            )
            detail.configure(state="disabled")

        ttk.Button(
            utama,
            text="Tutup",
            command=panel.destroy,
        ).pack(anchor="e", pady=(10, 0))

    def buka_deteksi(self):
        if TugasLatar.cegah_tutup(self.window):
            return

        if self.sibuk:
            messagebox.showinfo(
                "Proses berlangsung",
                "Tunggu sampai audit atau ekspor selesai.",
                parent=self.window,
            )
            return

        self.jendela_deteksi = JendelaDeteksi(self.window)

    def evaluasi_data_test(self):
        if TugasLatar.cegah_tutup(self.window):
            return

        if self.sibuk:
            messagebox.showinfo(
                "Proses berlangsung",
                "Tunggu sampai audit atau ekspor selesai.",
                parent=self.window,
            )
            return

        folder = filedialog.askdirectory(
            parent=self.window,
            title="Pilih folder ekspor dengan anotasi test lengkap",
            initialdir=self.root.parent,
        )

        if not folder:
            return

        model_path = filedialog.askopenfilename(
            parent=self.window,
            title="Pilih best.pt model akhir",
            initialdir=Path(folder) / "pelatihan",
            filetypes=[("Bobot YOLO", "*.pt")],
        )

        if not model_path:
            return

        self.tugas_evaluasi = TugasLatar(
            self.window,
            "Mengevaluasi model pada data test",
            lambda: EvaluasiModel(folder).jalankan(model_path),
            self.evaluasi_test_selesai,
        )

    def evaluasi_test_selesai(self, hasil):
        folder, laporan = hasil
        metrik = laporan["keseluruhan"]

        informasi = (
            "HASIL EVALUASI YOLOv8\n\n"
            f"Jumlah gambar : "
            f"{laporan['dataset']['jumlah_gambar']}\n\n"
            f"Precision     : {metrik['precision']:.2%}\n"
            f"Recall        : {metrik['recall']:.2%}\n"
            f"mAP50         : {metrik['mAP50']:.2%}\n"
            f"mAP50-95      : {metrik['mAP50_95']:.2%}\n\n"
            "Lokasi laporan:\n"
            f"{folder}\n\n"
            "Lokasi grafik:\n"
            f"{laporan['folder_grafik']}"
        )

        self.info_uji.set(informasi)

        messagebox.showinfo(
            "Evaluasi selesai",
            informasi,
            parent=self.window,
        )