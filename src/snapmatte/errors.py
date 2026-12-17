"""Typed errors. The API returns a remove.bg-compatible body: {"errors": [{"title": ...}]}."""


class SnapMatteError(Exception):
    """Base class for every error raised for a failed request."""

    def __init__(self, message: str, status: int = 0, retryable: bool = False):
        super().__init__(message)
        self.message = message
        #: HTTP status code, or 0 for network/timeout errors.
        self.status = status
        #: Whether retrying the same request might succeed.
        self.retryable = retryable


class AuthenticationError(SnapMatteError):
    """401/403: the API key is missing or not valid."""

    def __init__(self, message: str, status: int = 401):
        super().__init__(message, status, retryable=False)


class InsufficientCreditsError(SnapMatteError):
    """402: the account is out of credits. Top up to continue."""

    def __init__(self, message: str):
        super().__init__(message, 402, retryable=False)


class BadRequestError(SnapMatteError):
    """400: the request or image was rejected."""

    def __init__(self, message: str):
        super().__init__(message, 400, retryable=False)


class RateLimitError(SnapMatteError):
    """429: too many requests. Back off and retry."""

    def __init__(self, message: str):
        super().__init__(message, 429, retryable=True)


class ServerError(SnapMatteError):
    """5xx: the service failed to process the request."""

    def __init__(self, message: str, status: int = 500):
        super().__init__(message, status, retryable=True)


class ConnectionError(SnapMatteError):
    """A network failure or a timeout before any response arrived."""

    def __init__(self, message: str):
        super().__init__(message, 0, retryable=True)


def error_for_status(status: int, message: str) -> SnapMatteError:
    """Map an HTTP status and message to the right error type."""
    if status in (401, 403):
        return AuthenticationError(message, status)
    if status == 402:
        return InsufficientCreditsError(message)
    if status == 400:
        return BadRequestError(message)
    if status == 429:
        return RateLimitError(message)
    if status >= 500:
        return ServerError(message, status)
    return SnapMatteError(message, status, retryable=False)
