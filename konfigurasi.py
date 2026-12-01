from pathlib import Path
from PIL import Image


PROYEK = Path(__file__).resolve().parent
DATASET_DIR = PROYEK / "dataset"
DATABASE = PROYEK / "tinjauan_jagung.sqlite3"

KELAS = {
    "Blight": ("blight", "hawar"),
    "Common Rust": ("rust", "karat"),
    "Gray Leaf Spot": ("gray", "grey", "kelabu"),
    "Healthy": ("healthy", "sehat"),
}

EKSTENSI = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}

STATUS_AUDIT = (
    "Semua file",
    "Konflik label",
    "Duplikat identik",
    "Gagal dibaca",
    "Unik",
)

KOLOM_AUDIT = (
    "kelas", "file", "status", "grup",
    "lebar", "tinggi", "sha256", "catatan",
)

KOLOM_SPLIT = ("file", "kelas", "grup", "bagian", "alasan")

ERROR_GAMBAR = (OSError, ValueError, SyntaxError, Image.DecompressionBombError)
