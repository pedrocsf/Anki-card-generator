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

ANTHROPIC_MESSAGES_ENDPOINT = "https://api.anthropic.com/v1/messages"
ANTHROPIC_API_VERSION = "2023-06-01"
DEFAULT_CLAUDE_MODEL = "claude-sonnet-4-20250514"
DEFAULT_MAX_TOKENS = 1500
DEFAULT_TIMEOUT_SECONDS = 30.0


@dataclass(frozen=True)
class ClaudeProviderConfig:
    api_key: str
    model_name: str = DEFAULT_CLAUDE_MODEL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


class ClaudeLexicalProvider(LexicalGeneratorRepository):
    def __init__(
        self,
        config: ClaudeProviderConfig,
        http_session: requests.Session | None = None,
    ) -> None:
        self._config = config
        self._http_session = http_session or requests.Session()

    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        if not self._config.api_key.strip():
            raise LexicalProviderError("ANTHROPIC_API_KEY não configurada.")

        headers = {
            "x-api-key": self._config.api_key,
            "anthropic-version": ANTHROPIC_API_VERSION,
            "content-type": "application/json",
        }
        payload = {
            "model": self._config.model_name,
            "max_tokens": DEFAULT_MAX_TOKENS,
            "temperature": 0.2,
            "system": SYSTEM_INSTRUCTIONS,
            "messages": [{"role": "user", "content": build_user_prompt(raw_term)}],
        }
        try:
            response = self._http_session.post(
                ANTHROPIC_MESSAGES_ENDPOINT,
                headers=headers,
                json=payload,
                timeout=self._config.timeout_seconds,
            )
        except requests.RequestException as error:
            raise LexicalProviderError(f"Erro de rede ao consultar Claude: {error}") from error

        if response.status_code != 200:
            raise LexicalProviderError(
                f"Claude API retornou status {response.status_code}: {response.text[:200]}"
            )

        raw_text = self._extract_message_text(response.json())
        dto = parse_llm_lexical_json(raw_term, raw_text)
        return dto.to_domain()

    def _extract_message_text(self, response_payload: object) -> str:
        if not isinstance(response_payload, dict):
            raise LexicalProviderError("Resposta inválida da Claude API.")
        content_blocks = response_payload.get("content", [])
        if not isinstance(content_blocks, list) or not content_blocks:
            raise LexicalProviderError("Claude API não retornou blocos de conteúdo.")
        text_parts = [
            str(block.get("text", "")).strip()
            for block in content_blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        joined = "\n".join(part for part in text_parts if part)
        if not joined:
            raise LexicalProviderError("Texto vazio na resposta da Claude API.")
        return joined
