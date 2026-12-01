import hashlib
import os
from collections import defaultdict
from pathlib import Path
from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat
from konfigurasi import EKSTENSI, ERROR_GAMBAR
from riwayat_tinjauan import RiwayatTinjauan

class AuditorDataset:
    def __init__(self, root, folder_kelas, ambang_dhash=4):
        self.root = Path(root)
        self.folder_kelas = dict(folder_kelas)
        self.ambang_dhash = ambang_dhash

    def daftar_file(self):
        daftar = []

        def teruskan_error(error):
            raise error

        for kelas, nama_folder in self.folder_kelas.items():
            folder = self.root / nama_folder

            for lokasi, subfolder, nama_file in os.walk(
                folder, onerror=teruskan_error
            ):
                subfolder[:] = sorted(
                    nama for nama in subfolder if not nama.startswith(".")
                )

                for nama in sorted(nama_file):
                    path = Path(lokasi) / nama
                    if not nama.startswith(".") and path.suffix.lower() in EKSTENSI:
                        daftar.append((kelas, path))

        return daftar

    @staticmethod
    def hitung_sha256(path):
        hasil = hashlib.sha256()

        with path.open("rb") as file:
            for blok in iter(lambda: file.read(1024 * 1024), b""):
                hasil.update(blok)

        return hasil.hexdigest()

    @staticmethod
    def hitung_dhash(gambar):
        kecil = ImageOps.exif_transpose(gambar).convert("L")
        kecil = kecil.resize((9, 8), Image.Resampling.LANCZOS)
        piksel = kecil.tobytes()
        nilai = 0

        for y in range(8):
            for x in range(8):
                i = y * 9 + x
                nilai = (nilai << 1) | int(piksel[i] > piksel[i + 1])

        return nilai

    @staticmethod
    def tandai_duplikat(grup_hash):
        nomor = 0

        for anggota in grup_hash.values():
            if len(anggota) < 2:
                continue

            nomor += 1
            kelas = {baris["kelas"] for baris in anggota}
            status = "Konflik label" if len(kelas) > 1 else "Duplikat identik"

            for baris in anggota:
                baris["grup"] = f"G{nomor:03d}"
                baris["status"] = status

    def cari_pasangan_mirip(self, perwakilan):
        sebelumnya = []
        pasangan = []

        for kanan, hash_kanan in perwakilan.values():
            for kiri, hash_kiri in sebelumnya:
                jarak = (hash_kiri ^ hash_kanan).bit_count()

                if jarak <= self.ambang_dhash:
                    pasangan.append((jarak, kiri, kanan))

            sebelumnya.append((kanan, hash_kanan))

        pasangan.sort(key=lambda p: (p[0], p[1]["file"], p[2]["file"]))
        return pasangan

    @staticmethod
    def tekstur(path):
        """Menonjolkan detail lokal seperti tepi bercak dan tulang daun."""
        with Image.open(path) as gambar:
            abu = ImageOps.exif_transpose(gambar).convert("L")
            abu = abu.resize((256, 256), Image.Resampling.LANCZOS)

        halus = abu.filter(ImageFilter.GaussianBlur(3))
        return ImageChops.subtract(abu, halus, offset=128)

    @classmethod
    def cek_detail(cls, path_kiri, path_kanan):
        """Menghitung jumlah area yang cocok pada pergeseran terbaik."""
        kiri = cls.tekstur(path_kiri)
        kanan = cls.tekstur(path_kanan)
        terbaik = (0, -2.0, 0)

        for dy in (-2, 0, 2):
            for dx in (-2, 0, 2):
                skor = []

                for y in (8, 68, 128, 188):
                    for x in (8, 68, 128, 188):
                        p = kiri.crop((x, y, x + 60, y + 60))
                        q = kanan.crop(
                            (x + dx, y + dy, x + dx + 60, y + dy + 60)
                        )

                        stat_p = ImageStat.Stat(p)
                        stat_q = ImageStat.Stat(q)
                        sp = stat_p.stddev[0]
                        sq = stat_q.stddev[0]

                        # Area yang terlalu polos tidak memberi bukti tekstur.
                        if min(sp, sq) < 3:
                            continue

                        beda = ImageChops.difference(p, q)
                        mse = ImageStat.Stat(beda).rms[0] ** 2
                        delta = stat_p.mean[0] - stat_q.mean[0]

                        korelasi = (
                            sp**2 + sq**2 + delta**2 - mse
                        ) / (2 * sp * sq)

                        skor.append(korelasi)

                if skor:
                    cocok = sum(nilai >= 0.80 for nilai in skor)
                    rata = sum(skor) / len(skor)
                    terbaik = max(terbaik, (cocok, rata, len(skor)))

        cocok, _, dinilai = terbaik
        return cocok, dinilai

    def jalankan(self, kirim):
        try:
            daftar = self.daftar_file()
            hasil = []
            grup_hash = defaultdict(list)
            perwakilan = {}

            kirim(("progres", (0, len(daftar))))

            for nomor, (kelas, path) in enumerate(daftar, start=1):
                baris = {
                    "kelas": kelas,
                    "file": str(path.relative_to(self.root)),
                    "status": "Unik",
                    "grup": "",
                    "lebar": "",
                    "tinggi": "",
                    "sha256": "",
                    "catatan": "",
                }

                try:
                    sidik = self.hitung_sha256(path)

                    with Image.open(path) as gambar:
                        gambar.load()
                        baris["lebar"], baris["tinggi"] = gambar.size
                        rgb = ImageOps.exif_transpose(gambar).convert("RGB")
                        baris["piksel"] = hashlib.sha256(
                            str(rgb.size).encode() + rgb.tobytes()
                        ).hexdigest()

                        if sidik not in perwakilan:
                            dhash = self.hitung_dhash(gambar)
                            perwakilan[sidik] = (baris, dhash)

                    baris["dhash"] = perwakilan[sidik][1]
                    baris["sha256"] = sidik
                    grup_hash[baris["piksel"]].append(baris)

                except ERROR_GAMBAR as error:
                    baris["status"] = "Gagal dibaca"
                    baris["catatan"] = str(error)

                hasil.append(baris)

                if nomor % 20 == 0 or nomor == len(daftar):
                    kirim(("progres", (nomor, len(daftar))))

            self.tandai_duplikat(grup_hash)
            kirim(("tahap", "Mencari pasangan dengan pola visual serupa…"))
            pasangan = self.cari_pasangan_mirip(perwakilan)

            detail = {}
            for nomor, (_, kiri, kanan) in enumerate(pasangan, start=1):
                kirim(("tahap", f"Memeriksa detail pasangan {nomor}/{len(pasangan)}…"))
                kunci = RiwayatTinjauan.kunci(kiri, kanan)

                try:
                    cocok, dinilai = self.cek_detail(
                        self.root / kiri["file"],
                        self.root / kanan["file"],
                    )
                    detail[kunci] = (
                        f"{cocok}/16 area cocok · "
                        f"{dinilai} area memiliki tekstur yang dapat dinilai"
                    )
                except ERROR_GAMBAR as error:
                    detail[kunci] = f"Detail gagal dibaca: {error}"

            kirim(("selesai", (hasil, pasangan, detail)))

        except Exception as error:
            # Kesalahan pada thread audit diteruskan ke jendela utama.
            kirim(("error", str(error)))
