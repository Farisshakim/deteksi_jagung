from pathlib import Path

from PIL import Image

from penyimpanan_anotasi import PenyimpananAnotasi


class ModelAnotasi:
    def muat_prediksi(self, model_path):
        from ultralytics import YOLO

        path = Path(model_path).resolve()
        stat = path.stat()

        kunci = (
            str(path),
            stat.st_mtime_ns,
            stat.st_size,
        )

        if getattr(self, "_kunci_prediksi", None) != kunci:
            model = YOLO(str(path))
            expected = dict(
                enumerate(PenyimpananAnotasi.KELAS)
            )

            if model.task != "detect" or model.names != expected:
                raise ValueError(
                    "Pilih best.pt tiga penyakit proyek ini."
                )

            self._model_prediksi = model
            self._kunci_prediksi = kunci

        return self._model_prediksi
    @staticmethod
    def perangkat():
        import torch

        if torch.cuda.is_available():
            return 0

        if torch.backends.mps.is_available():
            return "mps"

        return "cpu"

    def latih(self, yaml_path, epochs=50):
        from ultralytics import YOLO

        model = YOLO("yolov8n.pt")

        model.train(
            data=str(yaml_path),
            epochs=epochs,
            imgsz=640,
            batch=4,
            workers=0,
            device=self.perangkat(),
            seed=42,
            patience=15,
            project=str(
                Path(yaml_path).parent / "runs"
            ),
            name="model_awal",
            exist_ok=False,
        )

        hasil = Path(model.trainer.best)

        if not hasil.is_file():
            raise ValueError(
                "Bobot model terbaik belum ditemukan."
            )

        return str(hasil)

    def usulkan(
        self,
        model_path,
        gambar,
        confidence,
    ):
        from ultralytics import YOLO

        model = self.muat_prediksi(model_path)

        expected = dict(
            enumerate(PenyimpananAnotasi.KELAS)
        )

        if (
            model.task != "detect"
            or model.names != expected
        ):
            raise ValueError(
                "Pilih best.pt hasil pelatihan "
                "tiga penyakit proyek ini."
            )

        rgb = Image.frombytes(
            "RGB",
            gambar.size,
            gambar.tobytes(),
        )

        result = model.predict(
            source=rgb,
            conf=confidence,
            imgsz=640,
            max_det=1000,
            device=self.perangkat(),
            verbose=False,
        )[0]

        lebar, tinggi = gambar.size
        hasil = []

        for box in result.boxes:
            x1, y1, x2, y2 = (
                box.xyxy[0].cpu().tolist()
            )

            x1 = max(0, min(lebar, x1))
            x2 = max(0, min(lebar, x2))
            y1 = max(0, min(tinggi, y1))
            y2 = max(0, min(tinggi, y2))

            if x2 - x1 >= 1 and y2 - y1 >= 1:
                hasil.append({
                    "kelas": expected[
                        int(box.cls.item())
                    ],
                    "xyxy": [x1, y1, x2, y2],
                    "confidence": float(
                        box.conf.item()
                    ),
                    "asal": "usulan_model",
                })

        return hasil