import csv
import json
import shutil
import tempfile

from collections import Counter
from pathlib import Path

from PIL import Image

from penyimpanan_anotasi import PenyimpananAnotasi


class DatasetModelAwal:
    def __init__(self, folder):
        self.repo = PenyimpananAnotasi(folder)

    def buat(self):
        manifest = self.repo.folder / "daftar_anotasi.csv"

        with manifest.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            rows = list(csv.DictReader(file))

        siap = []
        jumlah = Counter()
        objek = Counter()
        hashes = set()

        for row in rows:
            bagian = row["bagian"]

            if bagian not in ("train", "val", "test"):
                raise ValueError(
                    "Bagian dataset tidak dikenal."
                )

            if bagian == "test":
                continue

            gambar, label = self.repo.lokasi(row)

            if not label.exists():
                continue

            with Image.open(gambar) as image:
                ukuran = image.size

            status, kotak, _ = self.repo.baca(
                row,
                ukuran,
            )

            if status not in ("selesai", "negatif"):
                continue

            if row["sha256"] in hashes:
                raise ValueError(
                    "Foto identik ditemukan dalam dataset awal."
                )

            hashes.add(row["sha256"])
            siap.append((row, ukuran, kotak, status))
            jumlah[(bagian, status)] += 1

            for box in kotak:
                objek[(bagian, box["kelas"])] += 1

        kurang = [
            f"{bagian}: {kelas}"
            for bagian in ("train", "val")
            for kelas in self.repo.KELAS
            if objek[(bagian, kelas)] == 0
        ]

        if kurang:
            raise ValueError(
                "Selesaikan anotasi contoh setiap penyakit "
                "pada train dan val.\n\n"
                "Kelas tanpa kotak:\n"
                + "\n".join(kurang)
            )

        parent = self.repo.folder / "pelatihan"
        parent.mkdir(exist_ok=True)

        tujuan = Path(
            tempfile.mkdtemp(
                prefix="dataset_",
                dir=parent,
            )
        )

        try:
            for bagian in ("train", "val"):
                (tujuan / "images" / bagian).mkdir(
                    parents=True
                )
                (tujuan / "labels" / bagian).mkdir(
                    parents=True
                )

            laporan = []

            for row, ukuran, kotak, status in siap:
                gambar, _ = self.repo.lokasi(row)

                if (
                    self.repo.hash_file(gambar)
                    != row["sha256"]
                ):
                    raise ValueError(
                        "Gambar berubah selama persiapan."
                    )

                bagian = row["bagian"]
                nama = row["sha256"]

                # Pertahankan orientasi piksel yang digunakan
                # pada jendela anotasi, tanpa metadata EXIF.
                with Image.open(gambar) as image:
                    rgb = image.convert("RGB")

                    bersih = Image.frombytes(
                        "RGB",
                        rgb.size,
                        rgb.tobytes(),
                    )

                    bersih.save(
                        tujuan / "images" / bagian
                        / f"{nama}.png"
                    )

                lebar, tinggi = ukuran
                lines = []

                for box in kotak:
                    x1, y1, x2, y2 = box["xyxy"]
                    kelas = self.repo.KELAS.index(
                        box["kelas"]
                    )

                    tengah_x = (x1 + x2) / (2 * lebar)
                    tengah_y = (y1 + y2) / (2 * tinggi)
                    lebar_kotak = (x2 - x1) / lebar
                    tinggi_kotak = (y2 - y1) / tinggi

                    lines.append(
                        f"{kelas} "
                        f"{tengah_x:.8f} "
                        f"{tengah_y:.8f} "
                        f"{lebar_kotak:.8f} "
                        f"{tinggi_kotak:.8f}"
                    )

                label_tujuan = (
                    tujuan / "labels" / bagian
                    / f"{nama}.txt"
                )

                label_tujuan.write_text(
                    "\n".join(lines),
                    encoding="utf-8",
                )

                laporan.append({
                    "file": row["file_ekspor"],
                    "bagian": bagian,
                    "status": status,
                    "jumlah_kotak": len(kotak),
                })

            konfigurasi = {
                "path": str(tujuan.resolve()),
                "train": "images/train",
                "val": "images/val",
                "names": list(self.repo.KELAS),
            }

            # JSON merupakan bagian dari sintaks YAML.
            (tujuan / "data.yaml").write_text(
                json.dumps(konfigurasi, indent=2),
                encoding="utf-8",
            )

            (tujuan / "sumber.json").write_text(
                json.dumps(laporan, indent=2),
                encoding="utf-8",
            )

        except Exception:
            shutil.rmtree(tujuan, ignore_errors=True)
            raise

        ringkasan = "\n".join(
            f"{bagian}: "
            f"{jumlah[(bagian, 'selesai')]} foto bergejala, "
            f"{jumlah[(bagian, 'negatif')]} negatif"
            for bagian in ("train", "val")
        )

        return tujuan / "data.yaml", ringkasan