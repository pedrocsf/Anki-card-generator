from dataclasses import dataclass

from anki_french_cards.domain.entities.word_breakdown import WordBreakdown


@dataclass(frozen=True)
class ExampleSentence:
    sentence_fr: str
    highlighted_segment: str
    word_breakdowns: tuple[WordBreakdown, ...]
