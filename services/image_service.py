"""Validate receipt images without changing their resolution."""

import warnings
from dataclasses import dataclass
from io import BytesIO

from PIL import Image

import config

BYTES_PER_MB = 1_000_000
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


class ReceiptImageError(Exception):
    """An attachment could not be accepted."""


class UploadLimitError(ReceiptImageError):
    """The combined photos exceed the configured upload limit."""


@dataclass(frozen=True)
class ReceiptImage:
    name: str
    data: bytes
    mime_type: str


def validate_images(files: list[tuple[str, bytes]], existing_bytes: int) -> tuple[ReceiptImage, ...]:
    limit = config.upload_limit_mb()
    total_size = existing_bytes + sum(len(data) for _, data in files)
    if total_size > limit * BYTES_PER_MB:
        raise UploadLimitError(f"Receipt photos can total up to {limit} MB per submission.")

    images = []
    for name, data in files:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(data), formats=list(IMAGE_TYPES)) as image:
                    mime_type = IMAGE_TYPES[image.format]
                    image.verify()
                with Image.open(BytesIO(data), formats=list(IMAGE_TYPES)) as image:
                    image.load()
        except OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning:
            raise ReceiptImageError("A receipt image could not be read. Upload a valid JPEG, PNG, or WebP.") from None
        images.append(ReceiptImage(name, data, mime_type))
    return tuple(images)
