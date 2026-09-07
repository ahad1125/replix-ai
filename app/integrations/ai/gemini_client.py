import logging
from google import genai
from google.genai import types
from app.core.config import settings

logger = logging.getLogger("app.ai.gemini")

_client = genai.Client(api_key=settings.gemini_api_key)

async def generate_structured(
    system_instructions: str,
    user_message: str,
    response_schema: type,
) -> str:
    try:
        response = await _client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=user_message,
            config=types.GenerateContentConfig(
                system_instruction=system_instructions,
                response_mime_type="application/json",
                response_schema=response_schema,
                temperature=0.1,
            ),
        )
        return response.text
    except Exception:
        logger.exception("Gemini API call failed")
        raise