"""Domain-specific errors for Etsy HTTP interactions."""


class EtsyIntegrationError(Exception):
    """Base class for Etsy integration failures."""


class EtsyOAuthError(EtsyIntegrationError):
    """Token or authorization step failed (4xx from token endpoint, invalid state, etc.)."""


class EtsyRateLimitError(EtsyIntegrationError):
    """Etsy returned HTTP 429; respect Retry-After when present."""

    def __init__(self, message: str, retry_after_seconds: int | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
