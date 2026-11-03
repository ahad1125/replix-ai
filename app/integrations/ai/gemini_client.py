import logging
from google import genai
from google.genai import types
from app.core.config import settings
from copy import deepcopy

logger = logging.getLogger("app.ai.gemini")

_client = genai.Client(api_key=settings.gemini_api_key)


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
    try:
        gemini_schema = to_gemini_schema(response_schema)
        
        response = await _client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=user_message,
            config=types.GenerateContentConfig(
                system_instruction=system_instructions,
                response_mime_type="application/json",
                response_schema=gemini_schema,
                temperature=0.1,
            ),
        )
        return response.text
    except Exception:
        logger.exception("Gemini API call failed")
        raise