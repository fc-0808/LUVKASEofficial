"""Etsy Open API v3 OAuth 2.0 (authorization code + PKCE) client logic."""

from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from luvkase_etsy.config import Settings
from luvkase_etsy.db import oauth_repository as oauth_repo
from luvkase_etsy.exceptions import EtsyOAuthError, EtsyRateLimitError


def generate_pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) for PKCE S256 (RFC 7636)."""
    verifier_bytes = secrets.token_bytes(32)
    verifier = base64.urlsafe_b64encode(verifier_bytes).decode("ascii").rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    if len(verifier) < 43:
        raise RuntimeError("PKCE verifier unexpectedly short")
    return verifier, challenge


def build_authorization_url(
    settings: Settings,
    *,
    code_challenge: str,
    state: str,
    scopes: list[str] | None = None,
) -> str:
    scope_str = " ".join(scopes or settings.scope_list())
    params = {
        "response_type": "code",
        "client_id": settings.etsy_client_id,
        "redirect_uri": settings.etsy_redirect_uri,
        "scope": scope_str,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{settings.etsy_authorize_url}?{urlencode(params)}"


class EtsyOAuthService:
    """Handles Etsy OAuth endpoints, token storage, and proactive refresh."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _token_request(self, form: dict[str, str]) -> dict[str, Any]:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                self._settings.etsy_token_url,
                data=form,
                headers={"Accept": "application/json"},
            )

        if resp.status_code == 429:
            retry_raw = resp.headers.get("Retry-After")
            retry_seconds: int | None = None
            if retry_raw is not None and retry_raw.isdigit():
                retry_seconds = int(retry_raw)
            raise EtsyRateLimitError(
                "Etsy OAuth token endpoint returned HTTP 429 (rate limited).",
                retry_after_seconds=retry_seconds,
            )

        if resp.status_code >= 400:
            detail = resp.text
            try:
                detail = str(resp.json())
            except ValueError:
                pass
            raise EtsyOAuthError(
                f"Etsy token request failed with HTTP {resp.status_code}: {detail}"
            )

        return resp.json()

    def start_authorization(self, db: Session, scopes: list[str] | None = None) -> str:
        """Persist PKCE verifier keyed by `state`, return the Etsy authorize URL."""
        state = secrets.token_urlsafe(48)
        verifier, challenge = generate_pkce_pair()
        oauth_repo.save_pending_authorization(db, state=state, code_verifier=verifier)
        return build_authorization_url(
            self._settings,
            code_challenge=challenge,
            state=state,
            scopes=scopes,
        )

    def finish_authorization(self, db: Session, *, code: str, state: str) -> dict[str, Any]:
        """Exchange authorization code for tokens and persist them (row id=1)."""
        verifier = oauth_repo.pop_pending_authorization(db, state)
        if verifier is None:
            raise EtsyOAuthError(
                "Unknown or expired OAuth state. Restart the flow from /auth/etsy/start."
            )
        form: dict[str, str] = {
            "grant_type": "authorization_code",
            "client_id": self._settings.etsy_client_id,
            "redirect_uri": self._settings.etsy_redirect_uri,
            "code": code,
            "code_verifier": verifier,
        }
        if self._settings.etsy_client_secret:
            form["client_secret"] = self._settings.etsy_client_secret
        payload = self._token_request(form)
        return self._persist_token_response(db, payload)

    def refresh_access_token(self, db: Session) -> dict[str, Any]:
        """Use the stored refresh token to obtain a new access token (and rotated refresh)."""
        row = oauth_repo.get_stored_tokens(db)
        if row is None:
            raise EtsyOAuthError("No stored OAuth tokens. Complete the browser login first.")
        form: dict[str, str] = {
            "grant_type": "refresh_token",
            "client_id": self._settings.etsy_client_id,
            "refresh_token": row.refresh_token,
        }
        if self._settings.etsy_client_secret:
            form["client_secret"] = self._settings.etsy_client_secret
        payload = self._token_request(form)
        return self._persist_token_response(db, payload)

    def _persist_token_response(self, db: Session, data: dict[str, Any]) -> dict[str, Any]:
        try:
            access = data["access_token"]
            refresh = data["refresh_token"]
            expires_in = int(data["expires_in"])
        except (KeyError, TypeError, ValueError) as exc:
            raise EtsyOAuthError(f"Unexpected token JSON from Etsy: {data!r}") from exc

        oauth_repo.save_tokens(
            db,
            access_token=access,
            refresh_token=refresh,
            expires_in_seconds=expires_in,
        )
        return {
            "status": "ok",
            "access_token_prefix": f"{access[:12]}…",
            "expires_in_seconds": expires_in,
        }

    def get_valid_access_token(
        self,
        db: Session,
        *,
        safety_margin_seconds: int = 120,
    ) -> str:
        """Return a usable Bearer token, refreshing shortly before Etsy expiry (~1 hour)."""
        row = oauth_repo.get_stored_tokens(db)
        if row is None:
            raise EtsyOAuthError("Not authorized yet. Open GET /auth/etsy/start in a browser.")

        expires_at = row.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if expires_at <= datetime.now(timezone.utc) + timedelta(
            seconds=safety_margin_seconds
        ):
            self.refresh_access_token(db)
            row = oauth_repo.get_stored_tokens(db)
            if row is None:
                raise EtsyOAuthError("Token refresh succeeded but no row found (data bug).")

        return row.access_token
