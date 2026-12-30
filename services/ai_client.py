"""Gemini configuration and HTTP transport."""

import random
import time

import httpx

import config

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3


class AIError(Exception):
    """A safe, user-facing model failure."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class RequestTooLargeError(AIError):
    """The encoded request would exceed the application limit."""

    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


def post_with_retries(client: httpx.Client, url: httpx.URL, body: bytes) -> httpx.Response:
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = client.post(url, content=body)
        except httpx.InvalidURL, httpx.UnsupportedProtocol:
            raise AIError("The model URL is invalid. Check LLM_BASE_URL.", retryable=False) from None
        except httpx.DecodingError as error:
            raise AIError("The model response could not be decoded. Please retry.") from error
        except httpx.TransportError:
            pass
        else:
            if response.is_success:
                return response
            if response.status_code in (401, 403):
                raise AIError("The model denied access. Check the API key and project permissions.", retryable=False)
            if response.status_code == 413:
                raise RequestTooLargeError("The model rejected the request size. Try fewer or smaller photos.")
            if response.status_code not in RETRY_STATUSES:
                raise AIError(
                    "The model rejected the request. Check the configured model and endpoint.", retryable=False
                )
        if attempt + 1 < MAX_ATTEMPTS:
            time.sleep(2**attempt + random.random())
    raise AIError("The model is temporarily unavailable or has reached its quota. Try again shortly.")


def send(body: bytes) -> httpx.Response:
    try:
        api_key = config.api_key()
        timeout = config.timeout_seconds()
        url = config.endpoint()
    except config.ConfigurationError as error:
        raise AIError(str(error), retryable=False) from error

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=timeout, headers=headers) as client:
        return post_with_retries(client, url, body)
