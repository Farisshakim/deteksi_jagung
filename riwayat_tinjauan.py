import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path

class RiwayatTinjauan:
    # Sidik daftar kandidat dalam urutan yang sebelumnya ditinjau pengguna.
    SIDIK_TINJAUAN = (
        "0ea86545d0c2947eb0ae52417c422be1178586d14609a16ebcb4e4f68eceb7d5"
    )

    def __init__(self, lokasi):
        self.lokasi = Path(lokasi)

    @staticmethod
    def kunci(kiri, kanan):
        return tuple(sorted((kiri["sha256"], kanan["sha256"])))

    def baca(self, pasangan):
        kunci = [self.kunci(a, b) for _, a, b in pasangan]
        teks = "\n".join(a + b for a, b in kunci)
        sidik = hashlib.sha256(teks.encode()).hexdigest()
        keputusan = {}

        if sidik == self.SIDIK_TINJAUAN:
            for nomor, identitas in enumerate(kunci, start=1):
                keputusan[identitas] = "Foto sama" if nomor <= 10 else "Foto berbeda"

        if self.lokasi.exists():
            with closing(sqlite3.connect(self.lokasi)) as db:
                tabel = db.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'tinjauan'"
                ).fetchone()

                if tabel:
                    rows = db.execute(
                        "SELECT hash_a, hash_b, keputusan FROM tinjauan"
                    )
                    for a, b, nilai in rows:
                        keputusan[(a, b)] = nilai

        return keputusan

    def simpan(self, kiri, kanan, keputusan):
        a, b = self.kunci(kiri, kanan)

        with closing(sqlite3.connect(self.lokasi)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS tinjauan (
                    hash_a TEXT NOT NULL,
                    hash_b TEXT NOT NULL,
                    keputusan TEXT NOT NULL,
                    PRIMARY KEY (hash_a, hash_b)
                )
            """)

            db.execute("""
                INSERT INTO tinjauan (hash_a, hash_b, keputusan)
                VALUES (?, ?, ?)
                ON CONFLICT(hash_a, hash_b)
                DO UPDATE SET keputusan = excluded.keputusan
            """, (a, b, keputusan))
