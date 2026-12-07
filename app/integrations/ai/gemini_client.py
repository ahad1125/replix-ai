import asyncio
import logging
from copy import deepcopy
from google import genai
from google.genai import types
from google.genai.errors import APIError, ClientError
from app.core.config import settings

logger = logging.getLogger("app.ai.gemini")

GEMINI_TIMEOUT_SECONDS = 8.0
GEMINI_MAX_RETRIES = 2
GEMINI_MAX_OUTPUT_TOKENS = 300


def to_gemini_schema(pydantic_model: type) -> dict:
    schema = deepcopy(pydantic_model.model_json_schema())

    def sanitize(value):
        if isinstance(value, dict):
            value.pop("exclusiveMinimum", None)
            for child in value.values():
                sanitize(child)
        elif isinstance(value, list):
            for item in value:
                sanitize(item)

    sanitize(schema)
    return schema


async def generate_structured(
    system_instructions: str,
    user_message: str,
    response_schema: type,
) -> str:
    gemini_schema = to_gemini_schema(response_schema)
    last_exc: Exception | None = None

    async with genai.Client(api_key=settings.gemini_api_key).aio as aclient:
        for attempt in range(GEMINI_MAX_RETRIES + 1):
            try:
                coro = aclient.models.generate_content(
                    model=settings.gemini_model,
                    contents=user_message,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instructions,
                        response_mime_type="application/json",
                        response_schema=gemini_schema,
                        temperature=0.1,
                        max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS,
                    ),
                )
                response = await asyncio.wait_for(coro, timeout=GEMINI_TIMEOUT_SECONDS)
                return response.text
            except (asyncio.TimeoutError, APIError, ClientError) as exc:
                last_exc = exc
                err_str = str(exc)
                is_retryable = isinstance(exc, asyncio.TimeoutError) or any(
                    code in err_str for code in ("429", "500", "502", "503", "504", "RESOURCE_EXHAUSTED")
                )
                if not is_retryable or attempt >= GEMINI_MAX_RETRIES:
                    logger.exception("Gemini API call failed")
                    raise
                backoff = 0.5 * (2**attempt)
                logger.warning(f"Gemini transient error ({exc}); retrying in {backoff}s")
                await asyncio.sleep(backoff)
            except Exception:
                logger.exception("Gemini API call failed")
                raise

    assert last_exc is not None
    raise last_exc
