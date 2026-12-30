"""Streamlit chat entry point for technician expenses."""

from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

import config
from services import expense_service, image_service


def process_pending() -> None:
    with st.spinner("Checking your expenses…"):
        try:
            result = expense_service.process(st.session_state.pending_submission)
        except expense_service.ExpenseError as error:
            st.session_state.submission_failure = (str(error), error.retryable)
            return

    st.session_state.submission_failure = None
    st.session_state.expense_chat.append(("assistant", result.message, ()))
    if result.status != "needs_clarification":
        st.session_state.pending_submission = None


def render_chat() -> None:
    st.title("Technician Expenses")
    st.session_state.setdefault("expense_chat", [])
    st.session_state.setdefault("pending_submission", None)
    st.session_state.setdefault("submission_failure", None)

    for role, text, images in st.session_state.expense_chat:
        with st.chat_message(role):
            if text:
                st.text(text)
            for image in images:
                st.image(image.data, width=300)
                st.text(image.name)

    pending = st.session_state.pending_submission
    messages = pending.messages_for() if pending else None
    failure = st.session_state.submission_failure
    if failure:
        message, retryable = failure
        st.error(message if messages else f"Submission could not be confirmed as saved. {message}")
        if retryable and st.button("Retry submission"):
            process_pending()
            st.rerun()

    if pending is not None and st.button("Discard pending submission"):
        st.session_state.pending_submission = None
        st.session_state.submission_failure = None
        message = messages.discarded if messages else "Pending submission cleared."
        st.session_state.expense_chat.append(("assistant", message, ()))
        st.rerun()

    try:
        upload_limit = config.upload_limit_mb()
    except config.ConfigurationError as error:
        st.error(messages.upload_config if messages else str(error))
        return

    prompt = st.chat_input(
        "Reply to the question or attach another receipt photo" if pending else "Describe expenses or attach receipts",
        accept_file="multiple",
        file_type=["jpg", "jpeg", "png", "webp"],
        max_upload_size=upload_limit,
        disabled=failure is not None,
        key="expense_input",
    )
    if not prompt:
        return

    text = prompt.text.strip()
    files = [(file.name, file.getvalue()) for file in prompt.files]
    if not (text or files):
        return

    submission = pending or expense_service.Submission()
    try:
        turn = expense_service.add_turn(submission, text, files)
    except (config.ConfigurationError, image_service.ReceiptImageError) as error:
        messages = submission.messages_for(text)
        if not messages:
            st.error(str(error))
        elif isinstance(error, image_service.UploadLimitError):
            st.error(messages.upload_limit.replace("{limit}", str(upload_limit)))
        elif isinstance(error, config.ConfigurationError):
            st.error(messages.upload_config)
        else:
            st.error(messages.invalid_image)
        return

    st.session_state.pending_submission = submission
    st.session_state.expense_chat.append(("user", turn.text, turn.images))
    process_pending()
    st.rerun()


load_dotenv(Path(__file__).resolve().with_name(".env"))
st.set_page_config(page_title="Technician Expenses", page_icon="🧾")
st.navigation(
    [
        st.Page(render_chat, title="Expense Chat", default=True),
        st.Page("pages/1_Expenses_Dashboard.py", title="Saved Expenses", url_path="expenses"),
    ]
).run()
