import hashlib
import json
import math
import os
import tempfile

from pathlib import Path


class PenyimpananAnotasi:
    KELAS = ("Blight", "Common Rust", "Gray Leaf Spot")
    STATUS = ("draf", "selesai", "negatif")

    def __init__(self, folder):
        self.folder = Path(folder).resolve()

    def lokasi(self, row):
        nama = Path(row["file_ekspor"])
        gambar = (self.folder / nama).resolve()

        if nama.is_absolute() or self.folder not in gambar.parents:
            raise ValueError("Lokasi gambar tidak valid.")

        kode = hashlib.sha256(
            nama.as_posix().encode()
        ).hexdigest()

        label = self.folder / "anotasi" / f"{kode}.json"
        return gambar, label

    @staticmethod
    def hash_file(path):
        hasil = hashlib.sha256()

        with path.open("rb") as file:
            for blok in iter(lambda: file.read(1024 * 1024), b""):
                hasil.update(blok)

        return hasil.hexdigest()

    def baca(self, row, ukuran):
        gambar, label = self.lokasi(row)

        if self.hash_file(gambar) != row["sha256"]:
            raise ValueError(
                "Gambar berubah sejak ekspor. Periksa dataset."
            )

        if not label.exists():
            return "draf", [], None

        teks = label.read_text(encoding="utf-8")
        data = json.loads(teks)

        if (
            data["sha256"] != row["sha256"]
            or data["file"] != row["file_ekspor"]
            or data["ukuran"] != list(ukuran)
        ):
            raise ValueError(
                "Anotasi tidak cocok dengan gambar."
            )

        self.validasi(data["status"], data["kotak"], ukuran)
        return data["status"], data["kotak"], teks

    def validasi(self, status, kotak, ukuran):
        if status not in self.STATUS:
            raise ValueError("Status anotasi tidak dikenal.")

        if status == "selesai" and not kotak:
            raise ValueError(
                "Tambahkan kotak sebelum memilih selesai."
            )

        if status == "negatif" and kotak:
            raise ValueError(
                "Status negatif memerlukan daftar kotak kosong."
            )

        lebar, tinggi = ukuran

        for item in kotak:
            if item["kelas"] not in self.KELAS:
                raise ValueError("Label penyakit tidak dikenal.")

            x1, y1, x2, y2 = item["xyxy"]

            if not all(
                math.isfinite(v) for v in (x1, y1, x2, y2)
            ):
                raise ValueError(
                    "Koordinat harus berupa angka terbatas."
                )

            if not (
                0 <= x1 < x2 <= lebar
                and 0 <= y1 < y2 <= tinggi
            ):
                raise ValueError(
                    "Kotak berada di luar gambar."
                )

    def simpan(self, row, ukuran, status, kotak, versi):
        self.validasi(status, kotak, ukuran)
        gambar, label = self.lokasi(row)

        if self.hash_file(gambar) != row["sha256"]:
            raise ValueError(
                "Gambar berubah. Penyimpanan dihentikan."
            )

        terkini = (
            label.read_text(encoding="utf-8")
            if label.exists()
            else None
        )

        if terkini != versi:
            raise ValueError(
                "Anotasi telah berubah. Buka ulang gambar."
            )

        data = dict(
            file=row["file_ekspor"],
            sha256=row["sha256"],
            ukuran=list(ukuran),
            orientasi="piksel_asli",
            status=status,
            kotak=kotak,
        )

        teks = json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
        )

        label.parent.mkdir(parents=True, exist_ok=True)
        sementara = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=label.parent,
                delete=False,
            ) as file:
                sementara = Path(file.name)
                file.write(teks)
                file.flush()
                os.fsync(file.fileno())

            os.replace(sementara, label)

        finally:
            if sementara is not None:
                sementara.unlink(missing_ok=True)

        return teks