"""Scene image generation via Cloudflare Workers AI (FLUX.1 schnell).

Used by the shared video engine, so V1 and V2 get identical behaviour.

Error model:
  ImageUnavailable   no credentials / provider disabled        -> engine uses text cards
  ImageFatalError    auth failure or daily quota exhausted     -> engine stops asking for more images
  ImageError         one image failed (timeout, 5xx, filtered) -> engine falls back for that scene only
"""
import base64
import io
import time

import requests
from PIL import Image

from app.config import settings
from app.logging_config import get_logger

log = get_logger("yt.video.images")

_API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
_MAX_PROMPT_CHARS = 2000  # FLUX schnell accepts up to 2048
_RETRIES = 2


class ImageError(Exception):
    """A single image could not be generated."""


class ImageFatalError(ImageError):
    """Generation cannot succeed for the rest of this run (bad credentials or quota used up)."""


class ImageUnavailable(Exception):
    """Image generation is not configured."""


class ImageGenerator:
    def __init__(self) -> None:
        provider = settings.image_provider.strip().lower()
        if provider in {"", "none", "off", "disabled"}:
            raise ImageUnavailable("IMAGE_PROVIDER is disabled")
        if provider != "cloudflare":
            raise ImageUnavailable(f"Unsupported IMAGE_PROVIDER {provider!r} (use 'cloudflare' or 'none')")
        if not settings.cloudflare_account_id or not settings.cloudflare_api_token:
            raise ImageUnavailable("CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN are not set")
        self._url = _API.format(account=settings.cloudflare_account_id, model=settings.image_model)
        self._headers = {"Authorization": f"Bearer {settings.cloudflare_api_token}"}

    def generate(self, prompt: str) -> Image.Image:
        # Only prompt + steps: the REST endpoint rejects `seed` (HTTP 400, code 5006) even though the model docs list it.
        payload: dict = {"prompt": prompt[:_MAX_PROMPT_CHARS], "steps": max(1, min(settings.image_steps, 8))}

        last_error = "unknown error"
        for attempt in range(1, _RETRIES + 2):
            try:
                resp = requests.post(self._url, headers=self._headers, json=payload, timeout=90)
            except requests.RequestException as exc:
                last_error = f"network error: {exc}"
                log.warning("Image request failed (attempt %d): %s", attempt, last_error)
                time.sleep(2 * attempt)
                continue

            if resp.status_code in (401, 403):
                raise ImageFatalError(f"Cloudflare rejected the credentials (HTTP {resp.status_code}). Check CLOUDFLARE_API_TOKEN permissions (Workers AI) and CLOUDFLARE_ACCOUNT_ID.")
            if resp.status_code == 429 or "daily free allocation" in resp.text.lower():
                raise ImageFatalError("Cloudflare Workers AI free quota is used up for today (resets 00:00 UTC) or you are rate limited.")
            if resp.status_code >= 500:
                last_error = f"HTTP {resp.status_code}"
                log.warning("Image request got %s (attempt %d)", last_error, attempt)
                time.sleep(2 * attempt)
                continue
            if resp.status_code != 200:
                # 4xx other than auth/quota: bad prompt or content filter. Retrying will not help.
                raise ImageError(f"HTTP {resp.status_code}: {resp.text[:300]}")

            return self._decode(resp)

        raise ImageError(last_error)

    @staticmethod
    def _decode(resp: requests.Response) -> Image.Image:
        if resp.headers.get("content-type", "").startswith("image/"):
            raw = resp.content  # some models return the raw image bytes
        else:
            try:
                data = resp.json()
            except ValueError as exc:
                raise ImageError(f"Non-JSON response: {resp.text[:200]}") from exc
            if not data.get("success", True):
                raise ImageError(f"Cloudflare error: {data.get('errors')}")
            encoded = (data.get("result") or {}).get("image")
            if not encoded:
                raise ImageError(f"No image in response: {str(data)[:200]}")
            raw = base64.b64decode(encoded)
        try:
            img = Image.open(io.BytesIO(raw))
            img.load()
        except Exception as exc:
            raise ImageError(f"Could not decode image: {exc}") from exc
        return img.convert("RGB")
