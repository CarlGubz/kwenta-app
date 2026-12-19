import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import get_settings
from .routers import auth, clients, documents, ledger, review, webhooks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = get_settings()
if settings.auth_secret == "change-me-in-production":
    logging.getLogger("kuwenta").warning("AUTH_SECRET is the default value. Set it before deploying.")

app = FastAPI(title="Kuwenta API", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health", tags=["meta"])
def health():
    return {
        "status": "ok",
        "version": __version__,
        "ocr": "azure-docintel" if settings.ocr_enabled else "local",
        "structuring": "azure-openai" if settings.llm_enabled else "rules",
        "storage": settings.storage_backend,
    }


for r in (auth.router, clients.router, documents.router, review.router, ledger.router, webhooks.router):
    app.include_router(r)
