from typing import Any

import google.auth
from google.auth.transport.requests import Request
from openai import AsyncOpenAI

from app.core.config import Settings
from app.core.errors import MissingCredentialError


class GeminiVertexClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _require_config(self) -> None:
        missing = []
        if not self.settings.google_application_credentials:
            missing.append("GOOGLE_APPLICATION_CREDENTIALS")
        if not self.settings.gemini_project_id:
            missing.append("GEMINI_PROJECT_ID")
        if not self.settings.gemini_location:
            missing.append("GEMINI_LOCATION")
        if not self.settings.gemini_model:
            missing.append("GEMINI_MODEL")
        if missing:
            raise MissingCredentialError("Gemini Vertex AI", missing)

    async def complete_json(self, messages: list[dict[str, str]]) -> str:
        self._require_config()
        credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        credentials.refresh(Request())
        base_url = (
            f"https://{self.settings.gemini_location}-aiplatform.googleapis.com/v1beta1/"
            f"projects/{self.settings.gemini_project_id}/locations/{self.settings.gemini_location}/endpoints/openapi"
        )
        client = AsyncOpenAI(api_key=credentials.token, base_url=base_url)
        response = await client.chat.completions.create(
            model=self.settings.gemini_model,
            messages=messages,
            temperature=0.2,
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or "{}"


def compact_tool_context(tool_results: list[dict[str, Any]]) -> str:
    return "\n".join(str(result) for result in tool_results)

