"""Coordinate structured expense extraction and validate model responses."""

import httpx
from langfuse import observe

from database.models import ExtractionResult
from services.ai_client import AIError, send
from services.ai_payload import SubmissionTurn, request_body


def parse_response(response: httpx.Response) -> ExtractionResult:
    try:
        choice = response.json()["choices"][0]
        message = choice["message"]
        if message.get("refusal") or choice.get("finish_reason") in {"length", "content_filter"}:
            raise AIError("The model could not read this submission. Try again or enter the expense details as text.")
        return ExtractionResult.model_validate_json(message["content"])
    except KeyError, IndexError, TypeError, AttributeError, ValueError:
        raise AIError("The model returned an invalid expense response. Please try again.") from None


@observe(name="expense-extraction", as_type="generation", capture_input=False, capture_output=False)
def extract(turns: list[SubmissionTurn], questions: list[str], *, language: str | None = None) -> ExtractionResult:
    body = request_body(turns, questions, language=language)
    result = parse_response(send(body))
    if language and language != "und":
        if result.language != language:
            raise AIError("The response language changed unexpectedly. Please retry.")
    elif result.language != "und" and result.messages is None:
        raise AIError("The model omitted the chat translations. Please retry.")
    return result
