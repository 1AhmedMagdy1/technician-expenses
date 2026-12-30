# Technician Expenses

Technicians can submit expenses in any language supported by the configured Gemini model, attach receipt photos, and answer clarification questions in chat. Open **Saved Expenses** in the sidebar to see what was recorded.

## Run locally

Install [uv](https://docs.astral.sh/uv/) and have a Gemini API key ready. The project uses Python 3.15 or newer.

1. Run `uv sync`.
2. Create a local `.env` from `.env.example`, or add the missing settings to your existing `.env`. Set `LLM_API_KEY` to your Gemini API key.
3. Run `uv run streamlit run app.py`.

`LLM_MODEL` defaults to `gemini-3.5-flash-lite`. The example file also lists the base URL, reasoning effort, and timeout settings.

## Optional Langfuse tracing

Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env`. Set `LANGFUSE_BASE_URL` to your project region or self-hosted endpoint if it differs from the SDK's default. Restart Streamlit to load the settings.

The Langfuse `@observe` decorator records one `expense-extraction` generation per extraction call, with input and output capture disabled. Submit a synthetic receipt and look for the generation in the Tracing view.

## Receipt uploads and storage

Set `MAX_IMAGE_UPLOAD_MB` to a positive whole number to change the combined size limit for all photos in one submission, including clarification attachments. The default is 12 MB before base64 encoding, with one MB equal to 1,000,000 bytes. The app accepts JPEG, PNG, and WebP and caps the encoded model request separately at 18 MB. Reduce the number or size of photos if the request exceeds that cap.

Pending submissions and receipt photos are kept in the active Streamlit session. Confirmed expenses are stored in `data/expenses.sqlite3`, which the app creates automatically. The dashboard displays exact decimal amounts and save times in UTC.

Chat replies and expense descriptions follow the first identifiable language in each submission, even if later replies switch languages. Photos, numbers and currency codes alone leave the language undecided and replies default to English. The app caches translated confirmations, errors and discard messages for the submission. Before translations are available, errors and discard messages fall back to Arabic or English. Dashboard and navigation labels remain in English.

Select an expense on the dashboard to see receipt items in their printed order, language, and spelling. Missing or unreadable quantities and prices are left blank.

Use synthetic or redacted receipt photos for Gemini free-tier testing. Google may use free-tier submissions to improve its products under its [Gemini API terms](https://aistudio.google.com/docs/terms).

## Clarifications and retries

If an amount or currency is unclear, answer the question in chat. The app waits until the model marks the entire submission as clear before saving any expenses.

For connection problems, timeouts, rate limits and temporary server errors, the app makes up to three attempts. If **Retry submission** appears, use it to keep your text and photos. A database retry reuses the extracted expenses. For configuration or access errors, correct the settings and restart the app. For oversized requests, discard the pending submission and resend smaller photos.
