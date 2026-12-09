import csv
import hashlib
import shutil
import tempfile

from collections import Counter
from pathlib import Path


class PengeksporDataset:
    BAGIAN = {
        "latih": "train",
        "validasi": "val",
        "uji": "test",
    }

    TARGET = {
        "latih": 350,
        "validasi": 100,
        "uji": 50,
    }

    KELAS = {
        "Blight",
        "Common Rust",
        "Gray Leaf Spot",
        "Healthy",
    }

    KOLOM = (
        "file_asal",
        "file_ekspor",
        "kategori_asal",
        "bagian",
        "sha256",
        "status_anotasi",
    )

    def __init__(self, folder_dataset, manifest, hasil_audit):
        self.folder_dataset = Path(folder_dataset).resolve()
        self.manifest = [dict(row) for row in manifest]

        self.hash_audit = {
            row["file"]: row["sha256"]
            for row in hasil_audit
            if row.get("sha256")
        }

    @staticmethod
    def hitung_hash(path):
        hasil = hashlib.sha256()

        with path.open("rb") as file:
            for blok in iter(lambda: file.read(1024 * 1024), b""):
                hasil.update(blok)

        return hasil.hexdigest()

    def validasi_manifest(self):
        if not self.folder_dataset.is_dir():
            raise ValueError("Folder dataset tidak ditemukan.")

        jumlah = Counter()
        sumber_terpakai = set()
        records = []

        for row in self.manifest:
            nama = row.get("file", "")
            kelas = row.get("kelas", "")
            bagian = row.get("bagian", "")

            if kelas not in self.KELAS:
                raise ValueError(f"Kategori tidak dikenal: {kelas}")

            if bagian not in self.BAGIAN:
                raise ValueError(f"Bagian tidak dikenal: {bagian}")

            if not nama or Path(nama).is_absolute():
                raise ValueError(
                    f"Lokasi gambar harus relatif terhadap dataset: {nama}"
                )

            sumber = (self.folder_dataset / nama).resolve()

            try:
                sumber.relative_to(self.folder_dataset)
            except ValueError:
                raise ValueError(
                    f"Gambar berada di luar folder dataset: {nama}"
                )

            if not sumber.is_file():
                raise ValueError(f"Gambar tidak ditemukan: {nama}")

            if sumber in sumber_terpakai:
                raise ValueError(
                    f"Gambar terpilih lebih dari sekali: {nama}"
                )

            sidik = self.hash_audit.get(nama)

            if not sidik:
                raise ValueError(
                    f"Riwayat audit gambar tidak ditemukan: {nama}\n"
                    "Jalankan audit kembali."
                )

            # Identitas file menjadi nama keluaran yang konsisten.
            nama_ekspor = f"{sidik}{sumber.suffix.lower()}"
            bagian_ekspor = self.BAGIAN[bagian]

            records.append({
                "sumber": sumber,
                "file_asal": nama,
                "file_ekspor": (
                    f"images/{bagian_ekspor}/{nama_ekspor}"
                ),
                "kategori_asal": kelas,
                "bagian": bagian_ekspor,
                "sha256": sidik,
                "status_anotasi": "belum_ditinjau",
            })

            sumber_terpakai.add(sumber)
            jumlah[(kelas, bagian)] += 1

        masalah = []

        for kelas in sorted(self.KELAS):
            for bagian, target in self.TARGET.items():
                aktual = jumlah[(kelas, bagian)]

                if aktual != target:
                    masalah.append(
                        f"{kelas} / {bagian}: "
                        f"{aktual} gambar, target {target}"
                    )

        if masalah:
            raise ValueError(
                "Kuota dataset belum sesuai:\n"
                + "\n".join(masalah)
            )

        return records

    def ekspor(self, folder_tujuan, kirim_progres):
        tujuan = Path(folder_tujuan).absolute()
        tujuan_resolusi = tujuan.resolve()

        if (
            tujuan_resolusi == self.folder_dataset
            or self.folder_dataset in tujuan_resolusi.parents
        ):
            raise ValueError(
                "Simpan hasil ekspor di luar folder dataset sumber."
            )

        records = self.validasi_manifest()
        tujuan.parent.mkdir(parents=True, exist_ok=True)

        # Pembuatan folder secara eksklusif mencegah dua ekspor
        # menggunakan tujuan yang sama.
        try:
            tujuan.mkdir()
        except FileExistsError:
            raise ValueError(
                "Folder tujuan sudah ada. "
                "Gunakan nama folder ekspor yang baru."
            )

        try:
            with tempfile.TemporaryDirectory(
                prefix=".ekspor_jagung_",
                dir=tujuan.parent,
            ) as sementara:
                staging = Path(sementara)

                for bagian in self.BAGIAN.values():
                    (staging / "images" / bagian).mkdir(
                        parents=True
                    )

                hash_terpakai = {}

                for nomor, record in enumerate(records, start=1):
                    target = staging / record["file_ekspor"]
                    sidik = record["sha256"]

                    if sidik in hash_terpakai:
                        raise ValueError(
                            "Ditemukan dua file identik dalam pilihan:\n"
                            f"{hash_terpakai[sidik]}\n"
                            f"{record['file_asal']}\n"
                            "Jalankan audit dan seleksi kembali."
                        )

                    shutil.copy2(record["sumber"], target)

                    if self.hitung_hash(target) != sidik:
                        raise ValueError(
                            "Isi gambar berubah setelah audit:\n"
                            f"{record['file_asal']}\n"
                            "Jalankan audit kembali."
                        )

                    hash_terpakai[sidik] = record["file_asal"]
                    kirim_progres(nomor, len(records))

                with (staging / "daftar_anotasi.csv").open(
                    "w",
                    encoding="utf-8-sig",
                    newline="",
                ) as file:
                    writer = csv.DictWriter(
                        file,
                        fieldnames=self.KOLOM,
                        extrasaction="ignore",
                    )
                    writer.writeheader()
                    writer.writerows(records)

                for nama, kolom in (
                    (
                        "dataset_terpilih.csv",
                        ("kelas", "file"),
                    ),
                    (
                        "split_dataset_jagung.csv",
                        (
                            "file",
                            "kelas",
                            "grup",
                            "bagian",
                            "alasan",
                        ),
                    ),
                ):
                    with (staging / nama).open(
                        "w",
                        encoding="utf-8-sig",
                        newline="",
                    ) as file:
                        writer = csv.DictWriter(
                            file,
                            fieldnames=kolom,
                            extrasaction="ignore",
                        )

                        writer.writeheader()
                        writer.writerows(self.manifest)
                for item in staging.iterdir():
                    shutil.move(str(item), str(tujuan / item.name))

                (tujuan / "EKSPOR_SELESAI.txt").write_text(
                    "Ekspor 2000 gambar selesai.\n"
                    "Periksa daftar_anotasi.csv untuk memulai anotasi.\n",
                    encoding="utf-8",
                )

        except Exception:
            # Hanya menghapus tujuan baru milik proses ini.
            shutil.rmtree(tujuan, ignore_errors=True)
            raise

        return tujuan, Counter(
            record["bagian"] for record in records
        )