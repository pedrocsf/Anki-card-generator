from dataclasses import dataclass

from anki_french_cards.domain.entities.example_sentence import ExampleSentence
from anki_french_cards.domain.entities.word_breakdown import WordBreakdown


@dataclass(frozen=True)
class LexicalAnalysis:
    source_term: str
    canonical_french: str
    is_context_free: bool
    examples: tuple[ExampleSentence, ...]
    isolated_breakdowns: tuple[WordBreakdown, ...]
