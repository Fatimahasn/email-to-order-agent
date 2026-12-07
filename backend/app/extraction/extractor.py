import random
import time
from datetime import date

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.core.config import settings
from app.extraction.prompts import SYSTEM_RULES, build_prompt
from app.extraction.schemas import ExtractedOrder

RETRYABLE_CODES = {429, 500, 502, 503, 504}
class ExtractionError(RuntimeError):
    """The extraction could not produce a usable result."""


class GeminiOrderExtractor:
    def __init__(
        self,
        client,
        model: str,
        *,
        max_attempts: int = 4,
        base_delay: float = 2.0,
        sleep=time.sleep,
    ) -> None:
        # Client and sleep are passed in, so tests can use fakes (no network, no waiting)
        self._client = client
        self._model = model
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._sleep = sleep

    def _generate(self, prompt: str):
        for attempt in range(1, self._max_attempts + 1):
            try:
                return self._client.models.generate_content(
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
                retryable = getattr(exc, "code", None) in RETRYABLE_CODES
                if not retryable or attempt == self._max_attempts:
                    raise ExtractionError(
                        f"Gemini request failed after {attempt} attempt(s): {exc}"
                    ) from exc
                # 2s, 4s, 8s ... plus a little random jitter
                self._sleep(self._base_delay * 2 ** (attempt - 1) + random.uniform(0, 1))

    def extract(
        self, *, sender: str, subject: str | None, body: str, today: date
    ) -> ExtractedOrder:
        prompt = build_prompt(sender=sender, subject=subject, body=body, today=today)
        response = self._generate(prompt)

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