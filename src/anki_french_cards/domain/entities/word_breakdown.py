from dataclasses import dataclass


@dataclass(frozen=True)
class WordBreakdown:
    word: str
    grammatical_class: str
    meaning_pt: str
