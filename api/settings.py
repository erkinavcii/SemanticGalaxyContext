"""API ayarları: tümü ortam değişkenlerinden (ya da repo kökündeki `.env`'den) okunur.

| Değişken | Varsayılan | Anlamı |
|---|---|---|
| `API_TOKEN` | (yok) | Zorunlu. Uygulamanın gönderdiği Bearer token |
| `DATA_BACKEND` | `csv` | `csv` ya da `supabase` |
| `CSV_PATH` | `data.csv` | `csv` için dosya |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | (yok) | `supabase` için; anahtar asla repoya girmez |
| `ENCODER` | `onnx` | `onnx` (torch'suz) ya da `torch` (sentence-transformers) |
| `ONNX_REPO`, `ONNX_FILE` | src/onnx_encoder.py | ONNX modelinin Hugging Face konumu |
| `CACHE_DIR` | `.cache_api` | Embedding önbelleği ve UMAP durumu |
| `ENRICH_PER_MINUTE` | `20` | `/enrich` dakikalık sınırı |
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Settings:
    api_token: str = ""
    data_backend: str = "csv"
    csv_path: str = "data.csv"
    supabase_url: str = ""
    supabase_service_key: str = ""
    encoder: str = "onnx"
    onnx_repo: str = ""
    onnx_file: str = ""
    cache_dir: str = ".cache_api"
    enrich_per_minute: int = 20

    @classmethod
    def from_env(cls) -> Settings:
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
        env = os.environ.get
        return cls(
            api_token=env("API_TOKEN", ""),
            data_backend=env("DATA_BACKEND", "csv").lower(),
            csv_path=env("CSV_PATH", "data.csv"),
            supabase_url=env("SUPABASE_URL", ""),
            supabase_service_key=env("SUPABASE_SERVICE_KEY", ""),
            encoder=env("ENCODER", "onnx").lower(),
            onnx_repo=env("ONNX_REPO", ""),
            onnx_file=env("ONNX_FILE", ""),
            cache_dir=env("CACHE_DIR", ".cache_api"),
            enrich_per_minute=int(env("ENRICH_PER_MINUTE", "20")),
        )

    def build_store(self):
        from src.store import CsvStore, SupabaseStore

        if self.data_backend == "supabase":
            if not (self.supabase_url and self.supabase_service_key):
                raise RuntimeError("DATA_BACKEND=supabase için SUPABASE_URL ve SUPABASE_SERVICE_KEY gerekli.")
            return SupabaseStore(self.supabase_url, self.supabase_service_key)
        if self.data_backend == "csv":
            return CsvStore(self.csv_path)
        raise RuntimeError(f"Bilinmeyen DATA_BACKEND: {self.data_backend}")

    def build_encoder(self):
        """(encoder, model_adı)."""
        if self.encoder == "torch":
            from src.engine import load_sentence_transformer

            model, name, _ = load_sentence_transformer()
            return model, name
        from src import onnx_encoder as oe

        enc = oe.OnnxEncoder.from_hub(
            repo_id=self.onnx_repo or oe.DEFAULT_REPO,
            onnx_file=self.onnx_file or oe.DEFAULT_ONNX_FILE,
        )
        return enc, oe.ONNX_MODEL_NAME

    def build_kategorici(self):
        """Toplu aktarımda açıklamadan kategori bulan ayrı model; ilk aktarımda yüklenir."""
        from src.categories import KATEGORI_DOSYA, KATEGORI_REPO, Kategorici
        from src.onnx_encoder import OnnxEncoder

        return Kategorici(lambda: OnnxEncoder.from_hub(KATEGORI_REPO, KATEGORI_DOSYA), cache_dir=self.cache_dir)

    def build_service(self):
        from api.service import GalaxyService

        encoder, model_name = self.build_encoder()
        return GalaxyService(
            self.build_store(),
            encoder,
            model_name,
            cache_dir=self.cache_dir,
            kategorici=self.build_kategorici(),
        )
