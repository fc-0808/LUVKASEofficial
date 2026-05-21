from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from luvkase_etsy.api.router import api_router
from luvkase_etsy.config import get_settings
from luvkase_etsy.db import oauth_repository as oauth_repo
from luvkase_etsy.db.base import Base
from luvkase_etsy.db.session import get_engine, get_session_factory


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = get_engine(settings)
    Base.metadata.create_all(bind=engine)
    db = get_session_factory(settings)()
    try:
        oauth_repo.purge_stale_pending(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    application = FastAPI(
        title="LUVKASEofficial Etsy internal API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.include_router(api_router)
    return application


app = create_app()
