from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.exceptions.card_generation_error import (
    CardGenerationError,
    LexicalProviderError,
)
from anki_french_cards.domain.repositories.lexical_generator_repository import (
    LexicalGeneratorRepository,
)


class FallbackLexicalProvider(LexicalGeneratorRepository):
    def __init__(self, providers: tuple[LexicalGeneratorRepository, ...]) -> None:
        if not providers:
            raise ValueError("Ao menos um provedor lexical deve ser configurado.")
        self._providers = providers

    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        collected_errors: list[str] = []
        for provider in self._providers:
            provider_name = provider.__class__.__name__
            try:
                return provider.analyze_term(raw_term)
            except CardGenerationError as error:
                collected_errors.append(f"{provider_name}: {error}")

        joined_errors = " | ".join(collected_errors)
        raise LexicalProviderError(
            f"Todos os provedores falharam para '{raw_term}': {joined_errors}"
        )
