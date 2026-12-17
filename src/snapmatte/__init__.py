"""Official Python client for the SnapMatte background-removal API."""

from .client import RemoveBackgroundResult, SnapMatte
from .errors import (
    AuthenticationError,
    BadRequestError,
    ConnectionError,
    InsufficientCreditsError,
    RateLimitError,
    ServerError,
    SnapMatteError,
)

__version__ = "0.1.0"

__all__ = [
    "SnapMatte",
    "RemoveBackgroundResult",
    "SnapMatteError",
    "AuthenticationError",
    "BadRequestError",
    "ConnectionError",
    "InsufficientCreditsError",
    "RateLimitError",
    "ServerError",
    "__version__",
]
