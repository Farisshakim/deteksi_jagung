import random
from konfigurasi import KELAS


class PembagiDataset:
    def __init__(self, seed=42):
        self.seed = seed

    def susun(self, pilihan):
        jumlah = {k: len(pilihan.get(k, [])) for k in KELAS}
        kurang = [f"{k}: {n}/500" for k, n in jumlah.items() if n != 500]
        if kurang:
            raise ValueError("\n".join(kurang))
        rng = random.Random(self.seed)
        hasil = []
        for kelas in KELAS:
            files = sorted(pilihan[kelas])
            rng.shuffle(files)
            for i, nama in enumerate(files):
                bagian = "latih" if i < 350 else "validasi" if i < 450 else "uji"
                hasil.append(dict(file=nama, kelas=kelas, bagian=bagian,
                                  grup=nama, alasan="Perwakilan grup terpilih"))
        return hasil
