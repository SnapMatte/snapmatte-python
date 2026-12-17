"""SnapMatte API client."""

import binascii
import json
import os
import random
import socket
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple, Union
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .errors import ConnectionError, SnapMatteError, error_for_status

DEFAULT_BASE_URL = "https://api.snapmatte.com"
DEFAULT_TIMEOUT = 60.0
DEFAULT_MAX_RETRIES = 2

# SDK model name -> value the API accepts on the `model` param.
_MODEL_PARAM = {
    "fast": "fast",
    "standard": "standard",
    "portrait": "portrait",
    "product": "product",
    "premium": "premium",
    "high-res": "hires",
}

# A transport takes (method, url, headers, body, timeout) and returns
# (status, headers, content). It raises ConnectionError on a network failure.
Transport = Callable[
    [str, str, Dict[str, str], Optional[bytes], float],
    Tuple[int, Dict[str, str], bytes],
]

ImageSource = Union[bytes, bytearray, str, Path, Dict[str, str], Any]


@dataclass
class RemoveBackgroundResult:
    """The result of a removeBackground call."""

    image: bytes
    content_type: str
    model: Optional[str]
    credits_charged: Optional[int]


class SnapMatte:
    """Client for the SnapMatte background-removal API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        _transport: Optional[Transport] = None,
    ):
        key = api_key or os.environ.get("SNAPMATTE_API_KEY")
        if not key:
            raise SnapMatteError(
                "No API key. Pass api_key= or set SNAPMATTE_API_KEY.", 0, False
            )
        self.api_key = key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self._transport = _transport or _urllib_transport

    def remove_background(
        self,
        image: ImageSource,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> RemoveBackgroundResult:
        """Remove the background from an image and return a transparent PNG.

        ``image`` may be bytes, a file path (str or Path), a file-like object,
        ``{"url": ...}`` for a hosted image, or ``{"base64": ...}``.
        Transient failures are retried automatically with backoff.
        """
        retries = self.max_retries if max_retries is None else max_retries
        last: Optional[SnapMatteError] = None
        for attempt in range(retries + 1):
            try:
                return self._request(image, model, timeout)
            except SnapMatteError as err:
                last = err
                if not err.retryable or attempt == retries:
                    raise
                time.sleep(_backoff(attempt))
        raise last or ConnectionError("Request failed")

    def _request(
        self,
        image: ImageSource,
        model: Optional[str],
        timeout: Optional[float],
    ) -> RemoveBackgroundResult:
        body, content_type = _build_body(image)
        query = ""
        if model:
            if model not in _MODEL_PARAM:
                raise SnapMatteError("Unknown model: %s" % model, 0, False)
            query = "?model=" + _MODEL_PARAM[model]
        url = self.base_url + "/v1/removebg" + query

        headers = {"X-Api-Key": self.api_key}
        if content_type:
            headers["Content-Type"] = content_type

        status, resp_headers, content = self._transport(
            "POST", url, headers, body, self.timeout if timeout is None else timeout
        )

        if status < 200 or status >= 300:
            raise error_for_status(status, _read_error(content))

        charged = _header(resp_headers, "X-Credits-Charged")
        return RemoveBackgroundResult(
            image=content,
            content_type=_header(resp_headers, "Content-Type") or "image/png",
            model=_header(resp_headers, "X-Model-Tier"),
            credits_charged=int(charged) if charged is not None else None,
        )


def _backoff(attempt: int) -> float:
    base = min(8.0, 0.5 * (2 ** attempt))
    return base / 2 + random.random() * (base / 2)


def _header(headers: Dict[str, str], name: str) -> Optional[str]:
    lower = name.lower()
    for key, value in headers.items():
        if key.lower() == lower:
            return value
    return None


def _read_error(content: bytes) -> str:
    try:
        data = json.loads(content.decode("utf-8"))
        errors = data.get("errors")
        if errors and errors[0].get("title"):
            return errors[0]["title"]
    except Exception:
        pass
    return "Request failed"


def _build_body(image: ImageSource) -> Tuple[Optional[bytes], Optional[str]]:
    # {"base64": ...} goes as JSON; everything else as multipart form data.
    if isinstance(image, dict):
        if "base64" in image:
            payload = json.dumps({"image_file_b64": image["base64"]}).encode("utf-8")
            return payload, "application/json"
        if "url" in image:
            return _encode_multipart(field=("image_url", image["url"]))
        raise SnapMatteError("image dict must have 'url' or 'base64'.", 0, False)

    data, filename = _read_image_bytes(image)
    mime = _sniff_mime(data)
    ext = _MIME_EXT.get(mime, "jpg")
    if "." not in filename:
        filename = filename + "." + ext
    return _encode_multipart(file=("image_file", filename, data, mime))


def _read_image_bytes(image: ImageSource) -> Tuple[bytes, str]:
    if isinstance(image, (bytes, bytearray)):
        return bytes(image), "image"
    if isinstance(image, (str, Path)):
        path = Path(image)
        return path.read_bytes(), path.name
    read = getattr(image, "read", None)
    if callable(read):
        data = read()
        if isinstance(data, str):
            data = data.encode("utf-8")
        return bytes(data), getattr(image, "name", "image")
    raise SnapMatteError("Unsupported image type.", 0, False)


_MIME_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}


def _sniff_mime(b: bytes) -> str:
    """Detect an image mime from magic bytes, defaulting to image/jpeg."""
    if len(b) >= 3 and b[0] == 0xFF and b[1] == 0xD8 and b[2] == 0xFF:
        return "image/jpeg"
    if len(b) >= 8 and b[0:4] == b"\x89PNG":
        return "image/png"
    if len(b) >= 12 and b[0:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if len(b) >= 4 and b[0:4] in (b"GIF8",):
        return "image/gif"
    return "image/jpeg"


def _encode_multipart(file=None, field=None) -> Tuple[bytes, str]:
    boundary = "----snapmatte" + binascii.hexlify(os.urandom(16)).decode("ascii")
    buf = bytearray()
    sep = ("--" + boundary + "\r\n").encode("ascii")
    if field is not None:
        name, value = field
        buf += sep
        buf += ('Content-Disposition: form-data; name="%s"\r\n\r\n' % name).encode("utf-8")
        buf += str(value).encode("utf-8")
        buf += b"\r\n"
    if file is not None:
        # An image Content-Type is required: the server derives the upload's
        # mime from the part, and the provider rejects a non-image mime.
        name, filename, content, mime = file
        buf += sep
        buf += (
            'Content-Disposition: form-data; name="%s"; filename="%s"\r\n'
            % (name, filename)
        ).encode("utf-8")
        buf += ("Content-Type: %s\r\n\r\n" % mime).encode("ascii")
        buf += content
        buf += b"\r\n"
    buf += ("--" + boundary + "--\r\n").encode("ascii")
    return bytes(buf), "multipart/form-data; boundary=" + boundary


def _urllib_transport(
    method: str,
    url: str,
    headers: Dict[str, str],
    body: Optional[bytes],
    timeout: float,
) -> Tuple[int, Dict[str, str], bytes]:
    req = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except HTTPError as err:
        return err.code, dict(err.headers or {}), err.read()
    except (URLError, socket.timeout, TimeoutError) as err:
        reason = getattr(err, "reason", None) or err
        raise ConnectionError(str(reason) or "Network error")
