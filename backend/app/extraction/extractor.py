from datetime import date

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.core.config import settings
from app.extraction.prompts import SYSTEM_RULES, build_prompt
from app.extraction.schemas import ExtractedOrder


class ExtractionError(RuntimeError):
    """The extraction could not produce a usable result."""


class GeminiOrderExtractor:
    def __init__(self, client, model: str) -> None:
        # The client is passed in, so tests can hand in a fake one
        self._client = client
        self._model = model

    def extract(
        self, *, sender: str, subject: str | None, body: str, today: date
    ) -> ExtractedOrder:
        prompt = build_prompt(sender=sender, subject=subject, body=body, today=today)

        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_RULES,
                    response_mime_type="application/json",
                    response_schema=ExtractedOrder,
                    temperature=0,
                ),
            )
        except Exception as exc:
            raise ExtractionError(f"Gemini request failed: {exc}") from exc

        text = response.text
        if not text:
            raise ExtractionError("Gemini returned an empty response.")

        try:
            return ExtractedOrder.model_validate_json(text)
        except ValidationError as exc:
            raise ExtractionError(
                "Gemini returned data that does not match the schema."
            ) from exc


def build_extractor() -> GeminiOrderExtractor:
    key = settings.GEMINI_API_KEY
    if key is None or not key.get_secret_value():
        raise ExtractionError("GEMINI_API_KEY is not set in .env")
    client = genai.Client(api_key=key.get_secret_value())
    return GeminiOrderExtractor(client, settings.GEMINI_MODEL)