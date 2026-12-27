"""Semantic Galaxy mobil API (PLAN_MOBIL M2).

Çalıştırma (repo kökünden):
    API_TOKEN=... DATA_BACKEND=csv CSV_PATH=data.csv uvicorn api.main:app --port 8000

Ortam değişkenleri `api/settings.py` içinde. Tüm uçlar `Authorization: Bearer <API_TOKEN>` ister
(`/health` hariç). Hatalar `{"hata": kod, "mesaj": açıklama, ...}` biçimindedir.
"""

import hmac
import logging
import threading
import time
from collections import deque
from dataclasses import asdict
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from api.service import GalaxyService, ServiceError
from api.settings import Settings
from src.enrich import BLOCKED_ERROR, enrich

API_VERSION = "1.0.0"
IMPORT_BATCH_MAX = 100
logger = logging.getLogger("semantic_galaxy.api")


# --- istek gövdeleri ---
class NewBookmark(BaseModel):
    baslik: str = Field(max_length=300)
    aciklama: str = Field(max_length=5000)
    link: str = Field(default="", max_length=2000)
    tags: str | list[str] = ""
    gorsel: str = Field(default="", max_length=2000)
    force: bool = False
    kanal: str = Field(default="mobil", pattern="^(mobil|mobil_paylas)$")


class ImportItem(BaseModel):
    baslik: str = Field(max_length=300)
    link: str = Field(max_length=2000)
    aciklama: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=30)
    tarih: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    # Kullanıcının kendi grubu (Instagram koleksiyonu). Boşsa sunucu açıklamadan tahmin eder.
    kategori: str = Field(default="", max_length=200)


class ImportBatch(BaseModel):
    kayitlar: list[ImportItem] = Field(min_length=1, max_length=IMPORT_BATCH_MAX)
    kanal: str = Field(pattern="^(import_instagram|import_tarayici|import_csv)$")


class BookmarkPatch(BaseModel):
    baslik: str | None = Field(default=None, max_length=300)
    aciklama: str | None = Field(default=None, max_length=5000)
    link: str | None = Field(default=None, max_length=2000)
    tags: str | list[str] | None = None
    durum: str | None = None
    kategori: str | None = Field(default=None, max_length=200)


class EnrichRequest(BaseModel):
    url: str = Field(max_length=2000)


class TextRequest(BaseModel):
    metin: str = Field(max_length=5000)


class NoteRequest(BaseModel):
    not_: str = Field(default="", alias="not", max_length=2000)


class RateLimiter:
    """Süreç içi basit kayan pencere: `limit` istek / `window` saniye."""

    def __init__(self, limit: int, window: float = 60.0):
        self.limit, self.window = limit, window
        self.hits: deque[float] = deque()
        self.lock = threading.Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self.lock:
            while self.hits and now - self.hits[0] > self.window:
                self.hits.popleft()
            if len(self.hits) >= self.limit:
                return False
            self.hits.append(now)
            return True


def _error(status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"hata": code, "mesaj": message, **extra})


def create_app(settings: Settings, service_factory=None) -> FastAPI:
    """`service_factory()` -> GalaxyService. Verilmezse ayarlardan kurulur (ilk istekte, tembel)."""
    app = FastAPI(title="Semantic Galaxy API", version=API_VERSION)
    holder: dict = {}
    holder_lock = threading.Lock()
    enrich_limiter = RateLimiter(settings.enrich_per_minute)

    def get_service() -> GalaxyService:
        with holder_lock:
            if "svc" not in holder:
                holder["svc"] = (service_factory or settings.build_service)()
            return holder["svc"]

    def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
        if not settings.api_token:
            raise ServiceError(503, "token_tanimsiz", "Sunucuda API_TOKEN tanımlı değil.")
        expected = f"Bearer {settings.api_token}"
        if not authorization or not hmac.compare_digest(authorization.encode(), expected.encode()):
            raise ServiceError(401, "yetkisiz", "Geçersiz ya da eksik token.")

    @app.exception_handler(ServiceError)
    async def _service_error(_request: Request, exc: ServiceError):
        return _error(exc.status, exc.code, exc.message, **exc.extra)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError):
        return _error(422, "gecersiz_istek", "İstek alanları geçersiz.", ayrinti=exc.errors()[:5])

    auth = [Depends(require_token)]
    Svc = Annotated[GalaxyService, Depends(get_service)]
    TagsQ = Annotated[list[str] | None, Query()]

    @app.get("/health")
    def health():
        body = {"durum": "ok", "surum": API_VERSION, "token_tanimli": bool(settings.api_token)}
        if "svc" in holder:
            body.update(holder["svc"].stats())
        return body

    @app.get("/bookmarks", dependencies=auth)
    def list_bookmarks(
        svc: Svc,
        tags: TagsQ = None,
        mod: str = Query("or", pattern="^(and|or)$"),
        arsiv: bool = False,
        limit: int = Query(100, ge=1, le=500),
        offset: int = Query(0, ge=0),
        kategori: str = Query("", max_length=200),
    ):
        return svc.list(
            tags=tags, use_and=mod == "and", include_archived=arsiv, limit=limit, offset=offset, kategori=kategori
        )

    @app.get("/bookmarks/{rid}", dependencies=auth)
    def get_bookmark(rid: str, svc: Svc):
        return svc.get(rid)

    @app.post("/bookmarks", dependencies=auth, status_code=201)
    def add_bookmark(body: NewBookmark, svc: Svc):
        tags = ", ".join(body.tags) if isinstance(body.tags, list) else body.tags
        return svc.add(
            baslik=body.baslik,
            aciklama=body.aciklama,
            link=body.link,
            tags=tags,
            gorsel=body.gorsel,
            force=body.force,
            kanal=body.kanal,
        )

    @app.post("/bookmarks/bulk", dependencies=auth)
    def import_bookmarks(body: ImportBatch, svc: Svc):
        return svc.add_many([k.model_dump() for k in body.kayitlar], kanal=body.kanal)

    @app.patch("/bookmarks/{rid}", dependencies=auth)
    def patch_bookmark(rid: str, body: BookmarkPatch, svc: Svc):
        fields = body.model_dump(exclude_none=True)
        if isinstance(fields.get("tags"), list):
            fields["tags"] = ", ".join(fields["tags"])
        return svc.update(rid, fields)

    @app.delete("/bookmarks/{rid}", dependencies=auth)
    def archive_bookmark(rid: str, svc: Svc):
        return svc.update(rid, {"durum": "arsiv"})

    @app.get("/search", dependencies=auth)
    def search(
        svc: Svc,
        q: str = Query(..., max_length=500),
        tags: TagsQ = None,
        mod: str = Query("or", pattern="^(and|or)$"),
        arsiv: bool = False,
        min_skor: float = Query(0.0, ge=0.0, le=1.0),
        k: int = Query(20, ge=1, le=100),
        kategori: str = Query("", max_length=200),
    ):
        return svc.search(
            q,
            tags=tags,
            use_and=mod == "and",
            include_archived=arsiv,
            min_score=min_skor,
            limit=k,
            kategori=kategori,
        )

    @app.post("/enrich", dependencies=auth)
    def enrich_link(body: EnrichRequest):
        if not enrich_limiter.allow():
            raise ServiceError(429, "cok_istek", "Dakikalık link okuma sınırı doldu, biraz sonra dene.")
        meta = enrich(body.url)
        if meta.error == BLOCKED_ERROR:
            raise ServiceError(422, "ic_ag_engellendi", "Bu link iç ağ adresine çıkıyor; okunmadı.")
        data = asdict(meta)
        if not meta.url:
            raise ServiceError(422, "gecersiz_url", "Geçersiz link.")
        return data

    @app.post("/tags/suggest", dependencies=auth)
    def tag_suggest(body: TextRequest, svc: Svc):
        return {"etiketler": svc.suggest_tags(body.metin)}

    @app.get("/recall/today", dependencies=auth)
    def recall_today(svc: Svc):
        return svc.recall_today()

    @app.post("/recall/{rid}/{eylem}", dependencies=auth)
    def recall_action(rid: str, eylem: str, svc: Svc, body: NoteRequest | None = None):
        return svc.recall_action(rid, eylem, note=body.not_ if body else "")

    @app.get("/galaxy", dependencies=auth, response_class=HTMLResponse)
    def galaxy(svc: Svc, q: str = Query("", max_length=500), arsiv: bool = False):
        return HTMLResponse(svc.galaxy_html(q, include_archived=arsiv))

    @app.post("/galaxy/refit", dependencies=auth)
    def galaxy_refit(svc: Svc):
        return svc.refit()

    @app.get("/export.csv", dependencies=auth, response_class=PlainTextResponse)
    def export_csv(svc: Svc):
        return PlainTextResponse(
            svc.export_csv_text(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="semantic_galaxy_yedek.csv"'},
        )

    return app


def _build_default_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    return create_app(Settings.from_env())


app = _build_default_app()
