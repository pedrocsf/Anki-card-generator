import json
from pathlib import Path

from anki_french_cards.data.models.lexical_entry_dto import LexicalEntryDto
from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.exceptions.card_generation_error import (
    CardGenerationError,
    LexicalProviderError,
)
from anki_french_cards.domain.repositories.lexical_generator_repository import (
    LexicalGeneratorRepository,
)

AGENT_JSON_SCHEMA_EXAMPLE = """[
  {
    "source_term": "custo",
    "canonical_french": "coût",
    "is_context_free": false,
    "examples": [
      {
        "sentence_fr": "Le coût du voyage est très élevé.",
        "highlighted_segment": "coût",
        "word_breakdowns": [
          {"word": "Le", "grammatical_class": "artigo definido masculino", "meaning_pt": "o"},
          {"word": "Coût", "grammatical_class": "substantivo masculino", "meaning_pt": "custo; preço"},
          {"word": "Du", "grammatical_class": "artigo contraído masculino", "meaning_pt": "do"},
          {"word": "Voyage", "grammatical_class": "substantivo masculino", "meaning_pt": "viagem"},
          {"word": "Est", "grammatical_class": "verbo irregular — infinitivo: être", "meaning_pt": "é; está"},
          {"word": "Très", "grammatical_class": "advérbio", "meaning_pt": "muito"},
          {"word": "Élevé", "grammatical_class": "adjetivo — feminino: élevée", "meaning_pt": "alto; elevado"}
        ]
      }
    ],
    "isolated_breakdowns": []
  },
  {
    "source_term": "Comme ça !",
    "canonical_french": "Comme ça !",
    "is_context_free": true,
    "examples": [],
    "isolated_breakdowns": [
      {"word": "Comme ça !", "grammatical_class": "expressão idiomática", "meaning_pt": "assim!; desse jeito!"}
    ]
  }
]"""


class PrebuiltJsonLexicalProvider(LexicalGeneratorRepository):
    def __init__(
        self,
        ordered_terms: list[str],
        entries_by_key: dict[str, LexicalAnalysis],
    ) -> None:
        self._ordered_terms = ordered_terms
        self._entries_by_key = entries_by_key

    @classmethod
    def from_json_file(cls, json_path: Path) -> "PrebuiltJsonLexicalProvider":
        if not json_path.is_file():
            raise CardGenerationError(f"Arquivo JSON não encontrado: {json_path}")
        try:
            raw_content = json_path.read_text(encoding="utf-8")
            parsed = json.loads(raw_content)
        except (OSError, json.JSONDecodeError) as error:
            raise CardGenerationError(
                f"Falha ao ler o JSON estruturado '{json_path}': {error}"
            ) from error

        items = cls._extract_items_list(parsed)
        ordered_terms: list[str] = []
        entries_by_key: dict[str, LexicalAnalysis] = {}

        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                raise CardGenerationError(f"Item #{index} do JSON não é um objeto válido.")
            canonical_fr = str(item.get("canonical_french", "")).strip()
            source_term = str(item.get("source_term", "")).strip() or canonical_fr
            if not source_term or not canonical_fr:
                raise CardGenerationError(
                    f"Item #{index} do JSON precisa definir 'canonical_french'."
                )
            examples = item.get("examples", [])
            isolated = item.get("isolated_breakdowns", [])
            if not isinstance(examples, list) or not isinstance(isolated, list):
                raise CardGenerationError(
                    f"Item '{source_term}' possui 'examples' ou 'isolated_breakdowns' inválido."
                )

            dto = LexicalEntryDto(
                source_term=source_term,
                canonical_french=canonical_fr,
                is_context_free=bool(item.get("is_context_free", False)),
                examples=examples,
                isolated_breakdowns=isolated,
            )
            analysis = dto.to_domain()
            lookup_key = source_term.casefold()
            if lookup_key not in entries_by_key:
                ordered_terms.append(source_term)
            entries_by_key[lookup_key] = analysis
            entries_by_key[canonical_fr.casefold()] = analysis

        return cls(ordered_terms=ordered_terms, entries_by_key=entries_by_key)

    @property
    def ordered_terms(self) -> tuple[str, ...]:
        return tuple(self._ordered_terms)

    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        key = raw_term.strip().casefold()
        found = self._entries_by_key.get(key)
        if found is None:
            raise LexicalProviderError(
                f"Termo '{raw_term}' não encontrado no arquivo JSON fornecido."
            )
        return found

    @staticmethod
    def _extract_items_list(parsed: object) -> list[object]:
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            cards = parsed.get("cards")
            if isinstance(cards, list):
                return cards
            return [parsed]
        raise CardGenerationError("O JSON deve conter uma lista de cartões ou objeto {'cards': [...]}.")
