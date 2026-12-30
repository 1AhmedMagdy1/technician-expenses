"""Read application settings on demand after Streamlit loads the local environment."""

import math
import os

import httpx

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
MAX_REQUEST_BYTES = 18_000_000


class ConfigurationError(ValueError):
    """A setting needs correction before another submission can succeed."""


def _setting(name: str, default: str) -> str:
    return os.getenv(name, "").strip() or default


def model() -> str:
    return _setting("LLM_MODEL", DEFAULT_MODEL)


def reasoning_effort() -> str:
    return _setting("LLM_REASONING_EFFORT", "low")


def api_key() -> str:
    key = os.getenv("LLM_API_KEY", "").strip()
    if not key:
        raise ConfigurationError("The model API key is missing. Set LLM_API_KEY in .env.")
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ConfigurationError("The model API key is invalid. Check LLM_API_KEY in .env.")
    return key


def endpoint() -> httpx.URL:
    message = "The model URL is invalid. Check LLM_BASE_URL."
    try:
        url = httpx.URL(_setting("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/") + "/chat/completions")
    except httpx.InvalidURL as error:
        raise ConfigurationError(message) from error
    if url.scheme not in {"http", "https"} or not url.host or url.query or url.fragment:
        raise ConfigurationError(message)
    return url


def timeout_seconds() -> float:
    message = "LLM_TIMEOUT must be a positive number of seconds."
    try:
        timeout = float(_setting("LLM_TIMEOUT", "60"))
    except ValueError as error:
        raise ConfigurationError(message) from error
    if not math.isfinite(timeout) or timeout <= 0:
        raise ConfigurationError(message)
    return timeout


def upload_limit_mb() -> int:
    message = "MAX_IMAGE_UPLOAD_MB must be a positive whole number."
    try:
        limit = int(_setting("MAX_IMAGE_UPLOAD_MB", "12"))
    except ValueError as error:
        raise ConfigurationError(message) from error
    if limit <= 0:
        raise ConfigurationError(message)
    return limit
