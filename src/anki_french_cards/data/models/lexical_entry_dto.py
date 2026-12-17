from dataclasses import dataclass

from anki_french_cards.domain.entities.example_sentence import ExampleSentence
from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.entities.word_breakdown import WordBreakdown


@dataclass(frozen=True)
class LexicalEntryDto:
    source_term: str
    canonical_french: str
    is_context_free: bool
    examples: list[dict[str, object]]
    isolated_breakdowns: list[dict[str, str]]

    def to_domain(self) -> LexicalAnalysis:
        domain_examples = tuple(
            self._map_example(raw_example) for raw_example in self.examples
        )
        domain_isolated = tuple(
            self._map_breakdown(item) for item in self.isolated_breakdowns
        )
        return LexicalAnalysis(
            source_term=self.source_term,
            canonical_french=self.canonical_french,
            is_context_free=self.is_context_free,
            examples=domain_examples,
            isolated_breakdowns=domain_isolated,
        )

    def _map_example(self, raw_example: dict[str, object]) -> ExampleSentence:
        sentence_fr = str(raw_example.get("sentence_fr", "")).strip()
        highlighted_segment = str(raw_example.get("highlighted_segment", "")).strip()
        raw_breakdowns = raw_example.get("word_breakdowns", [])
        mapped_breakdowns: list[WordBreakdown] = []
        if isinstance(raw_breakdowns, list):
            for entry in raw_breakdowns:
                if isinstance(entry, dict):
                    mapped_breakdowns.append(self._map_breakdown(entry))
        return ExampleSentence(
            sentence_fr=sentence_fr,
            highlighted_segment=highlighted_segment,
            word_breakdowns=tuple(mapped_breakdowns),
        )

    def _map_breakdown(self, raw_item: dict[str, object]) -> WordBreakdown:
        return WordBreakdown(
            word=str(raw_item.get("word", "")).strip(),
            grammatical_class=str(raw_item.get("grammatical_class", "")).strip(),
            meaning_pt=str(raw_item.get("meaning_pt", "")).strip(),
        )
