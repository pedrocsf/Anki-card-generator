from abc import ABC, abstractmethod

from anki_french_cards.domain.entities.generation_request import (
    AnkiConnectPushRequest,
    AnkiConnectPushResult,
)


class AnkiConnectRepository(ABC):
    @abstractmethod
    def push_cards(self, request: AnkiConnectPushRequest) -> AnkiConnectPushResult:
        raise NotImplementedError
