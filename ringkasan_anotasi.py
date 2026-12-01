import csv
from collections import Counter

from PIL import Image

from konfigurasi import KELAS
from penyimpanan_anotasi import PenyimpananAnotasi


class RingkasanAnotasi:
    BAGIAN = ("train", "val", "test")
    STATUS = (
        "belum",
        "draf",
        "selesai",
        "negatif",
        "bermasalah",
    )

    def __init__(self, folder):
        self.repo = PenyimpananAnotasi(folder)

    def hitung(self):
        manifest = self.repo.folder / "daftar_anotasi.csv"

        with manifest.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            pembaca = csv.DictReader(file)

            wajib = {
                "file_ekspor",
                "kategori_asal",
                "bagian",
                "sha256",
            }

            if not wajib.issubset(pembaca.fieldnames or []):
                raise ValueError(
                    "Kolom daftar_anotasi.csv belum lengkap."
                )

            rows = list(pembaca)

        if not rows:
            raise ValueError("Daftar anotasi kosong.")

        # Periksa manifest sebelum menghitung agar hasil
        # tidak menghitung file yang sama lebih dari sekali.
        lokasi_tercatat = set()

        for nomor, row in enumerate(rows, start=2):
            if row["bagian"] not in self.BAGIAN:
                raise ValueError(
                    f"Baris {nomor}: bagian dataset tidak dikenal."
                )

            if row["kategori_asal"] not in KELAS:
                raise ValueError(
                    f"Baris {nomor}: kategori sumber tidak dikenal."
                )

            gambar, _ = self.repo.lokasi(row)

            if gambar in lokasi_tercatat:
                raise ValueError(
                    "Gambar tercatat lebih dari sekali:\n"
                    + row["file_ekspor"]
                )

            lokasi_tercatat.add(gambar)

        jumlah = Counter()
        masalah = []

        for row in rows:
            bagian = row["bagian"]
            kategori = row["kategori_asal"]

            try:
                gambar, _ = self.repo.lokasi(row)

                with Image.open(gambar) as image:
                    image.load()
                    ukuran = image.size

                # Memeriksa hash gambar, ukuran, status,
                # label kelas, dan koordinat kotak.
                status, _, versi = self.repo.baca(
                    row,
                    ukuran,
                )

                if versi is None:
                    status = "belum"

            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                OverflowError,
                SyntaxError,
                Image.DecompressionBombError,
            ) as error:
                status = "bermasalah"
                masalah.append(
                    f"{row['file_ekspor']}\n"
                    f"  {type(error).__name__}: {error}"
                )

            jumlah[(bagian, kategori, status)] += 1

        tabel = []
        total_status = Counter()

        for bagian in self.BAGIAN:
            for kategori in KELAS:
                nilai = {
                    status: jumlah[(bagian, kategori, status)]
                    for status in self.STATUS
                }

                total = sum(nilai.values())
                ditinjau = nilai["selesai"] + nilai["negatif"]
                persen = 100 * ditinjau / total if total else 0

                tabel.append((
                    bagian,
                    kategori,
                    total,
                    nilai["belum"],
                    nilai["draf"],
                    nilai["selesai"],
                    nilai["negatif"],
                    nilai["bermasalah"],
                    f"{persen:.1f}%",
                ))

                total_status.update(nilai)

        return {
            "folder": str(self.repo.folder),
            "tabel": tabel,
            "jumlah": len(rows),
            "status": dict(total_status),
            "masalah": masalah,
        }