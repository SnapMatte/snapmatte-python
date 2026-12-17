# snapmatte

Official Python client for the [SnapMatte](https://snapmatte.com) background-removal API. A drop-in replacement for remove.bg: same request shape, so your existing code works after you change the host and the key.

- Remove backgrounds in one call, get a transparent PNG back
- Built-in retries with backoff on transient failures
- Typed errors (out of credits, bad key, rate limited)
- No dependencies, works on Python 3.8+
- Ships a `snapmatte` CLI with a one-shot `removebg` and a `migrate` command

## Install

```bash
pip install snapmatte
```

## Quickstart

```python
from snapmatte import SnapMatte

client = SnapMatte()  # reads SNAPMATTE_API_KEY, or pass api_key="sm_live_..."

with open("photo.jpg", "rb") as f:
    result = client.remove_background(f.read())

with open("photo-nobg.png", "wb") as out:
    out.write(result.image)
```

`remove_background` accepts raw `bytes`, a file path (`str` or `Path`), a file-like object, a hosted image as `{"url": ...}`, or a base64 string as `{"base64": ...}`.

## Choosing a model

Omit `model` for the default (`standard`). Everyday models cost 1 credit; the high-detail ones cost 2.

| Model | Best for | Credits |
| --- | --- | --- |
| `fast` | bulk jobs and previews | 1 |
| `standard` | the all-rounder (default) | 1 |
| `portrait` | people | 1 |
| `product` | solid objects with crisp edges | 1 |
| `premium` | hair, fur and soft edges | 2 |
| `high-res` | extra detail on large images | 2 |

```python
client.remove_background(image_bytes, model="premium")
```

## Handling errors

Every failure raises a subclass of `SnapMatteError`.

```python
from snapmatte import SnapMatte, InsufficientCreditsError, RateLimitError

client = SnapMatte()
try:
    result = client.remove_background(image_bytes)
except InsufficientCreditsError:
    ...  # top up at https://snapmatte.com/dashboard/billing
except RateLimitError:
    ...  # already retried; back off further on your side
```

Error types: `AuthenticationError` (401/403), `InsufficientCreditsError` (402), `BadRequestError` (400), `RateLimitError` (429), `ServerError` (5xx), `ConnectionError` (network or timeout). Each carries `status` and `retryable`.

## Configuration

```python
SnapMatte(
    api_key="sm_live_...",              # or set SNAPMATTE_API_KEY
    base_url="https://api.snapmatte.com",  # default
    timeout=60,                          # seconds, per request
    max_retries=2,                       # transient failures only
)
```

## CLI

Installing the package adds a `snapmatte` command.

```bash
# Remove the background from one image
snapmatte removebg photo.jpg -o out.png -m premium

# Move an existing remove.bg codebase over (dry run, then apply)
snapmatte migrate ./src
snapmatte migrate ./src --write
```

`migrate` finds `api.remove.bg` in your code and rewrites the host to `api.snapmatte.com`. The rest of the URL is unchanged: SnapMatte serves both `/v1.0/removebg` (remove.bg's path) and the shorter `/v1/removebg`. After rewriting, swap your remove.bg key for a SnapMatte key.

## Migrating from remove.bg

1. Get a key in the [dashboard](https://snapmatte.com/dashboard).
2. Change the host from `api.remove.bg` to `api.snapmatte.com`. Keep the rest of the URL.
3. Use your SnapMatte key with the same `X-Api-Key` header.

That is the whole change. The request and response shapes match.

## License

MIT
