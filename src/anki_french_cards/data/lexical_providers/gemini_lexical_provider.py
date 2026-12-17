from dataclasses import dataclass

import requests

from anki_french_cards.data.lexical_providers.llm_prompt_builder import (
    SYSTEM_INSTRUCTIONS,
    build_user_prompt,
    parse_llm_lexical_json,
)
from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.exceptions.card_generation_error import LexicalProviderError
from anki_french_cards.domain.repositories.lexical_generator_repository import (
    LexicalGeneratorRepository,
)

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_TIMEOUT_SECONDS = 30.0


@dataclass(frozen=True)
class GeminiProviderConfig:
    api_key: str
    model_name: str = DEFAULT_GEMINI_MODEL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


class GeminiLexicalProvider(LexicalGeneratorRepository):
    def __init__(
        self,
        config: GeminiProviderConfig,
        http_session: requests.Session | None = None,
    ) -> None:
        self._config = config
        self._http_session = http_session or requests.Session()

    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        if not self._config.api_key.strip():
            raise LexicalProviderError("GEMINI_API_KEY não configurada.")

        endpoint = f"{GEMINI_API_BASE_URL}/{self._config.model_name}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTIONS}]},
            "contents": [{"role": "user", "parts": [{"text": build_user_prompt(raw_term)}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        try:
            response = self._http_session.post(
                endpoint,
                params={"key": self._config.api_key},
                json=payload,
                timeout=self._config.timeout_seconds,
            )
        except requests.RequestException as error:
            raise LexicalProviderError(f"Erro de rede ao consultar Gemini: {error}") from error

        if response.status_code != 200:
            raise LexicalProviderError(
                f"Gemini API retornou status {response.status_code}: {response.text[:200]}"
            )

        raw_text = self._extract_candidate_text(response.json())
        dto = parse_llm_lexical_json(raw_term, raw_text)
        return dto.to_domain()

    def _extract_candidate_text(self, response_payload: object) -> str:
        if not isinstance(response_payload, dict):
            raise LexicalProviderError("Resposta inválida da Gemini API.")
        candidates = response_payload.get("candidates", [])
        if not isinstance(candidates, list) or not candidates:
            raise LexicalProviderError("Gemini API não retornou candidatos.")
        first_candidate = candidates[0]
        if not isinstance(first_candidate, dict):
            raise LexicalProviderError("Candidato inválido na resposta da Gemini API.")
        content = first_candidate.get("content", {})
        parts = content.get("parts", []) if isinstance(content, dict) else []
        if not isinstance(parts, list) or not parts or not isinstance(parts[0], dict):
            raise LexicalProviderError("Conteúdo vazio na resposta da Gemini API.")
        return str(parts[0].get("text", "")).strip()
