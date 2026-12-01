import csv
import math

from PIL import Image

from model_anotasi import ModelAnotasi
from penyimpanan_anotasi import PenyimpananAnotasi


class AnotasiMassal:
    def __init__(self, folder):
        self.repo = PenyimpananAnotasi(folder)

    def jalankan(self, model_path, confidence=0.25, batas=50):
        if not math.isfinite(confidence) or not 0 < confidence < 1:
            raise ValueError(
                "Confidence harus di antara 0 dan 1."
            )

        if not isinstance(batas, int) or batas < 1:
            raise ValueError(
                "Batas gambar harus bilangan bulat positif."
            )

        manifest = self.repo.folder / "daftar_anotasi.csv"

        with manifest.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            pembaca = csv.DictReader(file)
            wajib = {"file_ekspor", "bagian", "sha256"}

            if not wajib.issubset(pembaca.fieldnames or []):
                raise ValueError(
                    "Kolom manifest belum lengkap."
                )

            rows = list(pembaca)

        kandidat = []
        tercatat = set()

        for row in rows:
            if row["bagian"] not in ("train", "val", "test"):
                raise ValueError(
                    "Bagian dataset tidak dikenal."
                )

            gambar, label = self.repo.lokasi(row)

            if gambar in tercatat:
                raise ValueError(
                    f"Gambar tercatat ganda: {gambar}"
                )

            tercatat.add(gambar)

            if row["bagian"] == "train" and not label.exists():
                kandidat.append(row)

        laporan = dict(
            kandidat=len(kandidat),
            tersimpan=0,
            tanpa_kotak=0,
            dilewati=0,
            gagal=[],
            dihentikan="",
        )

        if not kandidat:
            return laporan

        model = ModelAnotasi()
        model.muat_prediksi(model_path)

        for nomor, row in enumerate(kandidat[:batas], start=1):
            print(
                f"Usulan {nomor}/{min(batas, len(kandidat))}: "
                f"{row['file_ekspor']}",
                flush=True,
            )

            try:
                gambar, label = self.repo.lokasi(row)

                if label.exists():
                    laporan["dilewati"] += 1
                    continue

                with Image.open(gambar) as sumber:
                    rgb = sumber.convert("RGB")

                _, _, versi = self.repo.baca(
                    row,
                    rgb.size,
                )

                if versi is not None:
                    laporan["dilewati"] += 1
                    continue

            except (
                OSError,
                ValueError,
                SyntaxError,
                Image.DecompressionBombError,
            ) as error:
                laporan["gagal"].append(
                    f"{row['file_ekspor']}: {error}"
                )
                continue

            try:
                kotak = model.usulkan(
                    model_path,
                    rgb,
                    confidence,
                )

            except Exception as error:
                laporan["dihentikan"] = (
                    f"Prediksi gagal pada "
                    f"{row['file_ekspor']}: {error}"
                )
                break

            try:
                self.repo.simpan(
                    row,
                    rgb.size,
                    "draf",
                    kotak,
                    versi,
                )

            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
            ) as error:
                laporan["gagal"].append(
                    f"{row['file_ekspor']}: {error}"
                )
                continue

            laporan["tersimpan"] += 1

            if not kotak:
                laporan["tanpa_kotak"] += 1

        return laporan