from abc import ABC, abstractmethod

from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis


class LexicalGeneratorRepository(ABC):
    @abstractmethod
    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        raise NotImplementedError
