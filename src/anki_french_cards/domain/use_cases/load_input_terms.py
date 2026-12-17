from anki_french_cards.domain.entities.generation_request import InputTermsSource
from anki_french_cards.domain.exceptions.card_generation_error import EmptyTermListError
from anki_french_cards.domain.repositories.term_reader_repository import TermReaderRepository


class LoadInputTerms:
    def __init__(self, term_reader: TermReaderRepository) -> None:
        self._term_reader = term_reader

    def execute(self, source: InputTermsSource) -> list[str]:
        collected_terms: list[str] = []
        if source.file_path is not None:
            collected_terms.extend(self._term_reader.read_terms(source.file_path))
        collected_terms.extend(source.inline_terms)

        normalized_terms = self._deduplicate_preserving_order(collected_terms)
        if not normalized_terms:
            raise EmptyTermListError("Nenhum termo válido foi informado para gerar cartões.")
        return normalized_terms

    def _deduplicate_preserving_order(self, raw_terms: list[str]) -> list[str]:
        seen: set[str] = set()
        unique_terms: list[str] = []
        for item in raw_terms:
            cleaned = item.strip()
            if not cleaned:
                continue
            dedup_key = cleaned.casefold()
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            unique_terms.append(cleaned)
        return unique_terms
