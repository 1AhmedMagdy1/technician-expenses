"""Validated expenses and structured extraction results."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator, model_validator

Amount = Annotated[
    Decimal,
    Field(gt=0, allow_inf_nan=False),
    WithJsonSchema({"type": "string", "description": "Positive decimal with no currency or grouping symbols"}),
]
Currency = Annotated[
    str,
    Field(pattern=r"^[A-Z]{3}$"),
    WithJsonSchema({"type": "string", "description": "Three-letter ISO currency code"}),
]


class ReceiptItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    quantity: str | None
    unit_price: str | None
    line_total: str | None

    @field_validator("name")
    @classmethod
    def require_printed_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Receipt item name cannot be blank")
        return value

    @field_validator("quantity", "unit_price", "line_total")
    @classmethod
    def omit_blank_values(cls, value: str | None) -> str | None:
        return value if value and value.strip() else None


class Expense(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_serialization_defaults_required=True,
    )

    amount: Amount
    currency: Currency
    category: Literal["fuel", "parking", "spare_parts", "meals", "other"]
    description: str = Field(min_length=1)
    receipt_items: list[ReceiptItem] = Field(default_factory=list)

    @field_validator("amount", mode="before")
    @classmethod
    def validate_decimal_string(cls, value: object) -> object:
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
            raise ValueError("Amount must be a plain decimal string")
        return value


ChatText = Annotated[str, Field(min_length=1, max_length=300)]


class ChatMessages(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    saved_one: ChatText
    saved_many: ChatText
    no_expense: ChatText
    discarded: ChatText
    model_error: ChatText
    too_large: ChatText
    save_error: ChatText
    invalid_image: ChatText
    upload_limit: ChatText
    upload_config: ChatText

    @model_validator(mode="after")
    def validate_templates(self) -> Self:
        for key, text in self.model_dump().items():
            token = {"saved_many": "{count}", "upload_limit": "{limit}"}.get(key)
            if token:
                if text.count(token) != 1:
                    raise ValueError(f"Missing or repeated {token} in {key}")
                text = text.replace(token, "")
            if any(char in text for char in "{}\r\n"):
                raise ValueError(f"Invalid chat template for {key}")
        return self


class ExtractionResult(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_serialization_defaults_required=True,
    )

    language: str = Field(pattern=r"^[a-z]{2,3}$")
    messages: ChatMessages | None
    status: Literal["ready", "needs_clarification", "no_expense"]
    expenses: list[Expense]
    question: str | None

    @model_validator(mode="after")
    def validate_outcome(self) -> Self:
        if self.status == "ready" and self.expenses and self.question is None:
            return self
        if self.status == "needs_clarification" and not self.expenses and self.question:
            return self
        if self.status == "no_expense" and not self.expenses and self.question is None:
            return self
        raise ValueError("Fields do not match the extraction outcome")


class SavedExpense(Expense):
    submission_id: str
    saved_at: datetime
