"""Coordinate extraction, clarification, and persistence for a submission."""

from dataclasses import dataclass, field
from typing import Literal
from unicodedata import name
from uuid import uuid4

from database import db
from database.models import ChatMessages, Expense, ExtractionResult, SavedExpense
from services import ai_service, image_service
from services.ai_client import AIError, RequestTooLargeError
from services.ai_payload import SubmissionTurn

ARABIC_FALLBACK = ChatMessages(
    saved_one="تم حفظ مصروف واحد.",
    saved_many="تم حفظ المصروفات. العدد: {count}.",
    no_expense="لم يُعثر على أي مصروف في هذه الرسالة.",
    discarded="تم إلغاء الطلب المعلّق.",
    model_error="تعذّرت معالجة الطلب. يرجى إعادة المحاولة أو التواصل مع الدعم.",
    too_large="الطلب كبير جدًا. ابدأ من جديد بصور أقل أو أصغر حجمًا.",
    save_error="تعذّر حفظ المصروفات في قاعدة البيانات. يرجى إعادة المحاولة.",
    invalid_image="يرجى رفع صورة واضحة بصيغة JPEG أو PNG أو WebP.",
    upload_limit="الحد الأقصى لإجمالي حجم الصور هو {limit} ميغابايت لكل طلب.",
    upload_config="إعدادات رفع الصور غير صحيحة. يرجى التواصل مع الدعم.",
)


def _has_arabic_letters(text: str) -> bool:
    return any(character.isalpha() and name(character, "").startswith("ARABIC ") for character in text)


class ExpenseError(Exception):
    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass
class Submission:
    id: str = field(default_factory=lambda: uuid4().hex)
    turns: list[SubmissionTurn] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    ready_expenses: list[Expense] | None = None
    language_code: str | None = None
    translations: ChatMessages | None = None

    @property
    def language(self) -> str:
        if self.language_code:
            return self.language_code
        first_text = next((turn.text for turn in self.turns if any(character.isalpha() for character in turn.text)), "")
        return "Arabic" if _has_arabic_letters(first_text) else "English"

    def messages_for(self, text: str = "") -> ChatMessages | None:
        if self.translations:
            return self.translations
        if self.language in {"ar", "Arabic"} or (not self.language_code and _has_arabic_letters(text)):
            return ARABIC_FALLBACK
        return None


@dataclass(frozen=True)
class SubmissionResult:
    status: Literal["saved", "needs_clarification", "no_expense"]
    message: str


def add_turn(submission: Submission, text: str, files: list[tuple[str, bytes]]) -> SubmissionTurn:
    existing_bytes = sum(len(image.data) for turn in submission.turns for image in turn.images)
    images = image_service.validate_images(files, existing_bytes)
    turn = SubmissionTurn(text, images)
    submission.turns.append(turn)
    return turn


def _extract_expenses(submission: Submission) -> ExtractionResult:
    messages = submission.messages_for()
    try:
        return ai_service.extract(submission.turns, submission.questions, language=submission.language_code)
    except AIError as error:
        message = str(error)
        if messages and isinstance(error, RequestTooLargeError):
            message = messages.too_large
        elif messages and error.retryable:
            message = messages.model_error
        elif messages is ARABIC_FALLBACK:
            message = "تعذّرت معالجة الطلب. يرجى التواصل مع الدعم للتحقق من إعدادات الخدمة."
        raise ExpenseError(message, retryable=error.retryable) from error


def _update_language(submission: Submission, result: ExtractionResult) -> None:
    if submission.language_code or result.language == "und":
        return
    if any(char.isalpha() for turn in submission.turns for char in turn.text):
        submission.language_code = result.language
        submission.translations = result.messages


def process(submission: Submission) -> SubmissionResult:
    """Resolve the entire submission before saving. Reuse extracted expenses on a database retry."""
    if submission.ready_expenses is None:
        result = _extract_expenses(submission)
        _update_language(submission, result)
        messages = submission.messages_for()

        if result.status == "needs_clarification" and result.question:
            submission.questions.append(result.question)
            return SubmissionResult("needs_clarification", result.question)
        if result.status == "no_expense":
            message = messages.no_expense if messages else "No expense was found in this submission."
            return SubmissionResult("no_expense", message)
        submission.ready_expenses = result.expenses

    messages = submission.messages_for()
    saved = _save_expenses(submission.id, submission.ready_expenses, messages)
    return SubmissionResult("saved", _build_confirmation(saved, messages))


def _save_expenses(submission_id: str, expenses: list[Expense], messages: ChatMessages | None) -> list[SavedExpense]:
    try:
        return db.save_batch(submission_id, expenses)
    except db.DatabaseError as error:
        message = messages.save_error if messages else "The database could not save this submission. Please try again."
        raise ExpenseError(message) from error


def _build_confirmation(saved: list[SavedExpense], messages: ChatMessages | None) -> str:
    if messages:
        confirmation = (
            messages.saved_one if len(saved) == 1 else messages.saved_many.replace("{count}", str(len(saved)))
        )
    else:
        label = "expense" if len(saved) == 1 else "expenses"
        confirmation = f"Saved {len(saved)} {label}."
    lines = [confirmation]
    lines.extend(f"{item.amount:f} {item.currency} · {item.description}" for item in saved)
    return "\n".join(lines)


def list_saved() -> list[SavedExpense]:
    try:
        return db.list_expenses()
    except db.DatabaseError:
        raise ExpenseError("The saved expenses could not be loaded. Please try again.") from None
