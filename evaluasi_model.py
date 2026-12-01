import csv
import hashlib
import io
import json
import shutil
import tempfile

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from model_anotasi import ModelAnotasi
from penyimpanan_anotasi import PenyimpananAnotasi


class EvaluasiModel:
    KATEGORI = (
        "Blight",
        "Common Rust",
        "Gray Leaf Spot",
        "Healthy",
    )

    def __init__(self, folder):
        self.repo = PenyimpananAnotasi(folder)

    @staticmethod
    def tulis_json(path, data):
        path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def siapkan_test(self):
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
                raise ValueError("Kolom manifest belum lengkap.")

            rows = list(pembaca)

        lokasi = set()
        hashes = set()
        test = []

        for row in rows:
            if row["bagian"] not in ("train", "val", "test"):
                raise ValueError("Bagian dataset tidak dikenal.")

            if row["kategori_asal"] not in self.KATEGORI:
                raise ValueError("Kategori sumber tidak dikenal.")

            gambar, _ = self.repo.lokasi(row)

            if gambar in lokasi or row["sha256"] in hashes:
                raise ValueError(
                    "Ada gambar atau hash yang tercatat berulang "
                    "dalam manifest. Periksa pembagian dataset."
                )

            lokasi.add(gambar)
            hashes.add(row["sha256"])

            if row["bagian"] == "test":
                test.append(row)

        jumlah = Counter(
            row["kategori_asal"] for row in test
        )

        if any(jumlah[k] != 50 for k in self.KATEGORI):
            raise ValueError(
                "Evaluasi proyek ini memerlukan 50 gambar test "
                "per kategori, total 200 gambar.\n\n"
                + "\n".join(
                    f"{k}: {jumlah[k]}/50"
                    for k in self.KATEGORI
                )
            )

        parent = self.repo.folder / "evaluasi"
        parent.mkdir(exist_ok=True)

        tujuan = Path(
            tempfile.mkdtemp(prefix="test_", dir=parent)
        )

        objek = Counter()
        negatif = 0
        sumber = []

        try:
            # Train dan val sengaja kosong.
            # Salinan dataset ini hanya untuk evaluasi test.
            for bagian in ("train", "val", "test"):
                (tujuan / "images" / bagian).mkdir(
                    parents=True
                )
                (tujuan / "labels" / bagian).mkdir(
                    parents=True
                )

            for nomor, row in enumerate(test, start=1):
                gambar, _ = self.repo.lokasi(row)
                isi = gambar.read_bytes()

                if hashlib.sha256(isi).hexdigest() != row["sha256"]:
                    raise ValueError(
                        f"Gambar berubah: {row['file_ekspor']}"
                    )

                with Image.open(io.BytesIO(isi)) as image:
                    rgb = image.convert("RGB")

                status, kotak, versi = self.repo.baca(
                    row,
                    rgb.size,
                )

                if versi is None or status not in (
                    "selesai",
                    "negatif",
                ):
                    raise ValueError(
                        "Anotasi test belum lengkap:\n"
                        f"{row['file_ekspor']}\n\n"
                        "Periksa gambar, pilih selesai atau negatif, "
                        "lalu Simpan."
                    )

                nama = f"{nomor:04d}"
                lebar, tinggi = rgb.size

                # Sesuaikan dengan orientasi piksel
                # yang digunakan saat anotasi.
                bersih = Image.frombytes(
                    "RGB",
                    rgb.size,
                    rgb.tobytes(),
                )
                bersih.save(
                    tujuan / "images" / "test" / f"{nama}.png"
                )

                lines = []

                for item in kotak:
                    kelas = self.repo.KELAS.index(item["kelas"])
                    x1, y1, x2, y2 = item["xyxy"]

                    cx = (x1 + x2) / (2 * lebar)
                    cy = (y1 + y2) / (2 * tinggi)
                    w = (x2 - x1) / lebar
                    h = (y2 - y1) / tinggi

                    lines.append(
                        f"{kelas} {cx:.8f} {cy:.8f} "
                        f"{w:.8f} {h:.8f}"
                    )

                    objek[item["kelas"]] += 1

                (tujuan / "labels" / "test" / f"{nama}.txt").write_text(
                    "\n".join(lines),
                    encoding="utf-8",
                )

                if status == "negatif":
                    negatif += 1

                sumber.append({
                    "file_evaluasi": f"{nama}.png",
                    "file_asal": row["file_ekspor"],
                    "sha256_asal": row["sha256"],
                    "kategori_asal": row["kategori_asal"],
                    "anotasi": json.loads(versi),
                })

            kurang = [
                kelas
                for kelas in self.repo.KELAS
                if objek[kelas] == 0
            ]

            if kurang:
                raise ValueError(
                    "Data test tidak memiliki kotak untuk kelas:\n"
                    + "\n".join(kurang)
                    + "\nPeriksa anotasi dan komposisi data test."
                )

            self.tulis_json(
                tujuan / "data.yaml",
                {
                    "path": str(tujuan.resolve()),
                    "train": "images/train",
                    "val": "images/val",
                    "test": "images/test",
                    "names": list(self.repo.KELAS),
                },
            )

            self.tulis_json(
                tujuan / "sumber.json",
                sumber,
            )

        except Exception:
            shutil.rmtree(tujuan, ignore_errors=True)
            raise

        return tujuan, {
            "jumlah_gambar": len(test),
            "jumlah_negatif": negatif,
            "gambar_per_kategori": dict(jumlah),
            "kotak_per_kelas": dict(objek),
        }

    def jalankan(self, model_path):
        import ultralytics
        from ultralytics import YOLO

        model_path = Path(model_path).resolve()

        if not model_path.is_file():
            raise ValueError("File model tidak ditemukan.")

        hash_model = self.repo.hash_file(model_path)
        model = YOLO(str(model_path))

        expected = dict(enumerate(self.repo.KELAS))

        if model.task != "detect" or model.names != expected:
            raise ValueError(
                "Gunakan best.pt deteksi tiga penyakit proyek ini."
            )

        tujuan, ringkasan = self.siapkan_test()

        pengaturan = {
            "split": "test",
            "imgsz": 640,
            "batch": 4,
            "workers": 0,
            "conf": 0.001,
            "iou": 0.7,
            "max_det": 1000,
            "augment": False,
            "rect": False,
            "plots": True,
            "device": ModelAnotasi.perangkat(),
        }

        try:
            metrik = model.val(
                data=str(tujuan / "data.yaml"),
                project=str(tujuan),
                name="hasil",
                exist_ok=False,
                **pengaturan,
            )

            if self.repo.hash_file(model_path) != hash_model:
                raise ValueError(
                    "File model berubah selama evaluasi."
                )

            keseluruhan = {
                "precision": float(metrik.box.mp),
                "recall": float(metrik.box.mr),
                "mAP50": float(metrik.box.map50),
                "mAP50_95": float(metrik.box.map),
            }

            per_kelas = []

            for indeks, class_id in enumerate(
                metrik.box.ap_class_index
            ):
                p, r, ap50, ap = metrik.box.class_result(indeks)

                per_kelas.append({
                    "kelas": self.repo.KELAS[int(class_id)],
                    "precision": float(p),
                    "recall": float(r),
                    "AP50": float(ap50),
                    "AP50_95": float(ap),
                })

            laporan = {
                "waktu_utc": datetime.now(timezone.utc).isoformat(),
                "model": str(model_path),
                "sha256_model": hash_model,
                "versi_ultralytics": ultralytics.__version__,
                "pengaturan": pengaturan,
                "dataset": ringkasan,
                "keseluruhan": keseluruhan,
                "per_kelas": per_kelas,
                "folder_grafik": str(metrik.save_dir),
            }

            self.tulis_json(
                tujuan / "laporan_evaluasi.json",
                laporan,
            )

            with (tujuan / "metrik_per_kelas.csv").open(
                "w",
                encoding="utf-8",
                newline="",
            ) as file:
                penulis = csv.DictWriter(
                    file,
                    fieldnames=[
                        "kelas",
                        "precision",
                        "recall",
                        "AP50",
                        "AP50_95",
                    ],
                )
                penulis.writeheader()
                penulis.writerows(per_kelas)

        except Exception as error:
            (tujuan / "GAGAL.txt").write_text(
                str(error),
                encoding="utf-8",
            )
            raise RuntimeError(
                f"Evaluasi gagal: {error}\n\n"
                f"Salinan data tersedia di:\n{tujuan}"
            ) from error

        return tujuan, laporan