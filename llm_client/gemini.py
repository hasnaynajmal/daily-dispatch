import logging
import os
from typing import TypeVar

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-flash-lite-latest"
# Tried in order when the primary model is overloaded, rate-limited, or missing.
DEFAULT_FALLBACK_MODELS = "gemini-flash-latest"
_FALLBACK_STATUS_CODES = {404, 429, 500, 503, 504}


def _get_gemini_client() -> genai.Client:
    # Retry transient overload/rate-limit errors with exponential backoff.
    retry = types.HttpRetryOptions(
        attempts=5,
        initial_delay=5,
        max_delay=60,
        http_status_codes=[429, 500, 503, 504],
    )
    # Pin v1beta: google-genai 3.x defaults to v1, which lacks the `-latest`
    # model aliases and structured-output (response_schema) support.
    return genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options=types.HttpOptions(api_version="v1beta", retry_options=retry),
    )


def _models() -> list[str]:
    primary = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
    fallbacks = os.getenv("GEMINI_FALLBACK_MODELS") or DEFAULT_FALLBACK_MODELS
    models = [primary] + [m.strip() for m in fallbacks.split(",") if m.strip()]
    return list(dict.fromkeys(models))  # dedupe, keep order


def generate_structured(prompt: str, schema: type[T]) -> T:
    """Send a prompt to Gemini and parse the JSON response into `schema`.

    Falls back to the next model in the chain if one keeps failing with an
    overload, rate-limit, or not-found error after its own retries.
    """
    client = _get_gemini_client()
    models = _models()
    for i, model in enumerate(models):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        except errors.APIError as exc:
            if exc.code in _FALLBACK_STATUS_CODES and i < len(models) - 1:
                logger.warning(
                    "Gemini model %s failed (%s); falling back to %s.",
                    model, exc.code, models[i + 1],
                )
                continue
            raise
        if response.parsed is None:
            raise ValueError(f"Gemini returned no parseable output: {response.text!r}")
        return response.parsed
    raise RuntimeError("No Gemini models configured.")
