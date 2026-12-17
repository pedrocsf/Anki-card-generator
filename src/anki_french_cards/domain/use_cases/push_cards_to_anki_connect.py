from anki_french_cards.domain.entities.generation_request import (
    AnkiConnectPushRequest,
    AnkiConnectPushResult,
)
from anki_french_cards.domain.exceptions.card_generation_error import AnkiConnectError
from anki_french_cards.domain.repositories.anki_connect_repository import (
    AnkiConnectRepository,
)


class PushCardsToAnkiConnect:
    def __init__(self, anki_connect_repository: AnkiConnectRepository) -> None:
        self._anki_connect_repository = anki_connect_repository

    def execute(self, request: AnkiConnectPushRequest) -> AnkiConnectPushResult:
        if not request.cards:
            raise AnkiConnectError("Não há cartões gerados para enviar ao AnkiConnect.")
        if not request.deck_name.strip():
            raise AnkiConnectError("O nome do baralho de destino não pode ser vazio.")
        return self._anki_connect_repository.push_cards(request)
