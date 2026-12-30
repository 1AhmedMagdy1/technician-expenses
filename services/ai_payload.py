"""Build bounded multimodal requests for Gemini."""

import json
from base64 import b64encode
from dataclasses import dataclass

import config
from database.models import ExtractionResult
from services.ai_client import RequestTooLargeError
from services.ai_prompts import system_prompt
from services.image_service import ReceiptImage

OVERSIZED_REQUEST = "This request is too large. Start a new submission with fewer or smaller photos."


@dataclass(frozen=True)
class SubmissionTurn:
    text: str
    images: tuple[ReceiptImage, ...]


def build_messages(turns: list[SubmissionTurn], questions: list[str], language: str | None) -> list[dict]:
    messages = [{"role": "system", "content": system_prompt(language)}]
    for index, turn in enumerate(turns):
        if index:
            messages.append({"role": "assistant", "content": questions[index - 1]})
        content = []
        if turn.text:
            content.append({"type": "text", "text": turn.text})
        for image in turn.images:
            encoded = b64encode(image.data).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{image.mime_type};base64,{encoded}"},
                }
            )
        messages.append({"role": "user", "content": content})

    return messages


def request_body(
    turns: list[SubmissionTurn],
    questions: list[str],
    *,
    language: str | None = None,
    max_bytes: int = config.MAX_REQUEST_BYTES,
) -> bytes:
    encoded_image_bytes = sum(4 * ((len(image.data) + 2) // 3) for turn in turns for image in turn.images)
    if encoded_image_bytes > max_bytes:
        raise RequestTooLargeError(OVERSIZED_REQUEST)

    body = json.dumps(
        {
            "model": config.model(),
            "messages": build_messages(turns, questions, language),
            "reasoning_effort": config.reasoning_effort(),
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "ExpenseExtraction",
                    "strict": True,
                    "schema": ExtractionResult.model_json_schema(mode="serialization"),
                },
            },
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(body) > max_bytes:
        raise RequestTooLargeError(OVERSIZED_REQUEST)
    return body
