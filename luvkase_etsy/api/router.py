from fastapi import APIRouter

from luvkase_etsy.api.routes import health, oauth

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(oauth.router)
