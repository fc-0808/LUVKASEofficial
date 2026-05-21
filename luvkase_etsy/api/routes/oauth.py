from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from luvkase_etsy.config import Settings, get_settings
from luvkase_etsy.db import oauth_repository as oauth_repo
from luvkase_etsy.db.session import get_db
from luvkase_etsy.exceptions import EtsyOAuthError, EtsyRateLimitError
from luvkase_etsy.services.etsy_oauth import EtsyOAuthService

router = APIRouter(prefix="/auth/etsy", tags=["oauth"])


def get_oauth_service(settings: Settings = Depends(get_settings)) -> EtsyOAuthService:
    return EtsyOAuthService(settings)


@router.get("/start")
def start_oauth(
    db: Session = Depends(get_db),
    oauth: EtsyOAuthService = Depends(get_oauth_service),
) -> RedirectResponse:
    """Begin the Etsy browser consent flow (PKCE + state stored in SQLite)."""
    url = oauth.start_authorization(db)
    return RedirectResponse(url, status_code=status.HTTP_302_FOUND)


@router.get("/callback")
def oauth_callback(
    db: Session = Depends(get_db),
    oauth: EtsyOAuthService = Depends(get_oauth_service),
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
) -> dict:
    """Etsy redirects here after consent; exchanges `code` for tokens."""
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": error,
                "error_description": error_description,
            },
        )
    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing `code` or `state` query parameters.",
        )
    try:
        return oauth.finish_authorization(db, code=code, state=state)
    except EtsyRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"message": str(exc), "retry_after_seconds": exc.retry_after_seconds},
        ) from exc
    except EtsyOAuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/refresh")
def refresh_token(
    db: Session = Depends(get_db),
    oauth: EtsyOAuthService = Depends(get_oauth_service),
) -> dict:
    """Manually refresh tokens (normally `get_valid_access_token` does this automatically)."""
    try:
        return oauth.refresh_access_token(db)
    except EtsyRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"message": str(exc), "retry_after_seconds": exc.retry_after_seconds},
        ) from exc
    except EtsyOAuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/status")
def token_status(db: Session = Depends(get_db)) -> dict:
    """Non-secret summary of whether OAuth storage is populated."""
    row = oauth_repo.get_stored_tokens(db)
    if row is None:
        return {"authorized": False}
    return {
        "authorized": True,
        "access_token_prefix": f"{row.access_token[:12]}…",
        "expires_at": row.expires_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }
