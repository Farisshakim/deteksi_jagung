import tkinter as tk
from aplikasi_audit import AplikasiAudit
from auditor_dataset import AuditorDataset
from pembagi_dataset import PembagiDataset
from riwayat_tinjauan import RiwayatTinjauan


def main():
    window = tk.Tk()
    AplikasiAudit(window)
    window.mainloop()


if __name__ == "__main__":
    main()
