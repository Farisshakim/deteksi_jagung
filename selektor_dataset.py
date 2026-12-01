from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from PIL import Image, ImageOps


class SelektorDataset:
    ekstensi = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

    def __init__(self, dataset, target=500, kelas=None):
        self.dataset = Path(dataset)
        self.target = target
        self.foto = {}
        self.kelas = list(kelas) if kelas is not None else sorted(p.name for p in self.dataset.iterdir()
                            if p.is_dir() and not p.name.startswith("."))
        if len(self.kelas) != 4:
            raise ValueError("Folder dataset harus berisi empat subfolder kategori.")
        self.gagal = []

    @classmethod
    def dari_audit(cls, hasil):
        from konfigurasi import KELAS, DATASET_DIR
        selektor = cls(DATASET_DIR, kelas=KELAS)
        for row in hasil:
            if row["sha256"]:
                item = (row["kelas"], row["file"], row["dhash"])
                selektor.foto.setdefault(row["piksel"], []).append(item)
        return selektor

    def pindai(self):
        self.foto.clear()
        self.gagal.clear()
        for kelas in self.kelas:
            folder = self.dataset / kelas
            for p in sorted(folder.rglob("*")):
                if p.suffix.lower() not in self.ekstensi or not p.is_file():
                    continue
                rel = p.relative_to(self.dataset).as_posix()
                try:
                    with Image.open(p) as sumber:
                        foto = ImageOps.exif_transpose(sumber).convert("RGB")
                        digest = sha256(str(foto.size).encode() + foto.tobytes()).hexdigest()
                        kecil = foto.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
                        piksel = list(kecil.getdata())
                except (OSError, ValueError, Image.DecompressionBombError) as exc:
                    self.gagal.append((rel, str(exc)))
                    continue
                bits = [piksel[y*9+x] > piksel[y*9+x+1] for y in range(8) for x in range(8)]
                dhash = sum(int(bit) << i for i, bit in enumerate(bits))
                self.foto.setdefault(digest, []).append((kelas, rel, dhash))

    def pilih(self, keputusan, label):
        konflik = []
        induk = {digest: digest for digest in self.foto}

        def akar(k):
            while induk[k] != k:
                induk[k] = induk[induk[k]]
                k = induk[k]
            return k

        for (a, b), status in keputusan.items():
            if status == "sama" and a in induk and b in induk:
                induk[akar(b)] = akar(a)
        tunda = set()
        for (a, b), status in keputusan.items():
            if a in induk and b in induk:
                if status == "ragu" or (status == "berbeda" and akar(a) == akar(b)):
                    tunda.update((akar(a), akar(b)))
        grup = defaultdict(list)
        for digest, salinan in self.foto.items():
            for nama, rel, dhash in salinan:
                grup[akar(digest)].append((nama, rel, dhash, digest))

        daftar = []
        for id_grup, anggota in grup.items():
            if id_grup in tunda:
                continue
            kelas = {item[0] for item in anggota}
            kunci = "|".join(sorted({item[3] for item in anggota}))
            if len(kelas) > 1 and label.get(kunci) not in kelas:
                konflik.append((kunci, [(n, r, h) for n, r, h, d in anggota]))
                continue
            boleh = [i for i in anggota if len(kelas) == 1 or i[0] == label[kunci]]
            daftar.append((min(boleh), anggota))

        terpilih = {nama: [] for nama in self.kelas}
        diterima = []
        tinjau = []
        for (nama, rel, _, _), anggota in sorted(daftar):
            if len(terpilih[nama]) >= self.target:
                continue
            pasangan = []
            for _, r, h, d in anggota:
                for _, r2, h2, d2 in diterima:
                    k = tuple(sorted((d, d2)))
                    if (h ^ h2).bit_count() <= 4 and keputusan.get(k) != "berbeda":
                        pasangan.append((k, r2, r))
            if pasangan:
                tinjau.extend(pasangan)
                continue
            terpilih[nama].append(rel)
            diterima.extend(anggota)
        return terpilih, konflik, tinjau
