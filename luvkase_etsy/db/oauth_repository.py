"""Persistence helpers for OAuth PKCE handoff and token storage."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from luvkase_etsy.db.models import OAuthPendingAuthorization, OAuthTokenRecord


def save_pending_authorization(db: Session, *, state: str, code_verifier: str) -> None:
    db.merge(
        OAuthPendingAuthorization(state=state, code_verifier=code_verifier),
    )
    db.commit()


def pop_pending_authorization(db: Session, state: str) -> str | None:
    row = db.get(OAuthPendingAuthorization, state)
    if row is None:
        return None
    verifier = row.code_verifier
    db.delete(row)
    db.commit()
    return verifier


def purge_stale_pending(db: Session, max_age: timedelta = timedelta(hours=1)) -> None:
    cutoff = datetime.now(timezone.utc) - max_age
    db.execute(
        delete(OAuthPendingAuthorization).where(OAuthPendingAuthorization.created_at < cutoff)
    )
    db.commit()


TOKEN_ROW_ID = 1


def save_tokens(
    db: Session,
    *,
    access_token: str,
    refresh_token: str,
    expires_in_seconds: int,
) -> OAuthTokenRecord:
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)
    now = datetime.now(timezone.utc)
    row = db.get(OAuthTokenRecord, TOKEN_ROW_ID)
    if row is None:
        row = OAuthTokenRecord(
            id=TOKEN_ROW_ID,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
            updated_at=now,
        )
        db.add(row)
    else:
        row.access_token = access_token
        row.refresh_token = refresh_token
        row.expires_at = expires_at
        row.updated_at = now
    db.commit()
    db.refresh(row)
    return row


def get_stored_tokens(db: Session) -> OAuthTokenRecord | None:
    return db.get(OAuthTokenRecord, TOKEN_ROW_ID)
