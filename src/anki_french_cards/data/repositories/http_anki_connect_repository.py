import base64
from dataclasses import dataclass

import requests

from anki_french_cards.domain.entities.audio_clip import AudioClip
from anki_french_cards.domain.entities.card_draft import BASIC_NOTETYPE_NAME, CardDraft
from anki_french_cards.domain.entities.generation_request import (
    AnkiConnectPushRequest,
    AnkiConnectPushResult,
)
from anki_french_cards.domain.exceptions.card_generation_error import AnkiConnectError
from anki_french_cards.domain.repositories.anki_connect_repository import (
    AnkiConnectRepository,
)

DEFAULT_ANKI_CONNECT_URL = "http://127.0.0.1:8765"
ANKI_CONNECT_PROTOCOL_VERSION = 6
ANKI_CONNECT_ADDON_CODE = "2055492159"
DEFAULT_TIMEOUT_SECONDS = 10.0
FALLBACK_NOTETYPE_CANDIDATES = ("Basic", "Básico", "Basico")


@dataclass(frozen=True)
class AnkiConnectConfig:
    endpoint_url: str = DEFAULT_ANKI_CONNECT_URL
    preferred_notetype: str = BASIC_NOTETYPE_NAME
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


class HttpAnkiConnectRepository(AnkiConnectRepository):
    def __init__(
        self,
        config: AnkiConnectConfig | None = None,
        http_session: requests.Session | None = None,
    ) -> None:
        self._config = config or AnkiConnectConfig()
        self._http_session = http_session or requests.Session()

    def push_cards(self, request: AnkiConnectPushRequest) -> AnkiConnectPushResult:
        deck_name = request.deck_name.strip()
        self._verify_connection()
        self._invoke("createDeck", {"deck": deck_name})
        notetype_name, field_pair = self._resolve_notetype_and_fields()

        uploaded_media: set[str] = set()
        added_count = 0
        skipped_duplicates = 0

        for card in request.cards:
            self._upload_card_media(card, uploaded_media)
            note_payload = self._build_note_payload(
                deck_name,
                notetype_name,
                (field_pair, card),
            )
            can_add = self._invoke("canAddNotes", {"notes": [note_payload]})
            if isinstance(can_add, list) and can_add and not bool(can_add[0]):
                skipped_duplicates += 1
                continue
            self._invoke("addNote", {"note": note_payload})
            added_count += 1

        return AnkiConnectPushResult(
            deck_name=deck_name,
            added_count=added_count,
            skipped_duplicates_count=skipped_duplicates,
        )

    def _verify_connection(self) -> None:
        version = self._invoke("version", {})
        if not isinstance(version, int):
            raise AnkiConnectError("Resposta inesperada ao verificar versão do AnkiConnect.")

    def _resolve_notetype_and_fields(self) -> tuple[str, tuple[str, str]]:
        available_models = self._invoke("modelNames", {})
        model_list = [str(m) for m in available_models] if isinstance(available_models, list) else []

        chosen_model = self._config.preferred_notetype
        if model_list and chosen_model not in model_list:
            matched = next((c for c in FALLBACK_NOTETYPE_CANDIDATES if c in model_list), None)
            chosen_model = matched or model_list[0]

        raw_fields = self._invoke("modelFieldNames", {"modelName": chosen_model})
        if isinstance(raw_fields, list) and len(raw_fields) >= 2:
            return chosen_model, (str(raw_fields[0]), str(raw_fields[1]))
        return chosen_model, ("Front", "Back")

    def _upload_card_media(self, card: CardDraft, uploaded_media: set[str]) -> None:
        for clip in card.audio_clips:
            if clip.filename in uploaded_media:
                continue
            self._store_media_clip(clip)
            uploaded_media.add(clip.filename)

    def _store_media_clip(self, clip: AudioClip) -> None:
        if not clip.file_path.is_file():
            raise AnkiConnectError(f"Arquivo de áudio não encontrado: {clip.file_path}")
        encoded = base64.b64encode(clip.file_path.read_bytes()).decode("ascii")
        self._invoke(
            "storeMediaFile",
            {
                "filename": clip.filename,
                "data": encoded,
            },
        )

    def _build_note_payload(
        self,
        deck_name: str,
        notetype_name: str,
        fields_and_card: tuple[tuple[str, str], CardDraft],
    ) -> dict[str, object]:
        (front_field, back_field), card = fields_and_card
        return {
            "deckName": deck_name,
            "modelName": notetype_name,
            "fields": {
                front_field: card.front_html,
                back_field: card.back_html,
            },
            "options": {
                "allowDuplicate": False,
                "duplicateScope": "deck",
            },
            "tags": [],
        }

    def _invoke(self, action: str, params: dict[str, object]) -> object:
        body: dict[str, object] = {
            "action": action,
            "version": ANKI_CONNECT_PROTOCOL_VERSION,
            "params": params,
        }
        try:
            response = self._http_session.post(
                self._config.endpoint_url,
                json=body,
                timeout=self._config.timeout_seconds,
            )
        except requests.RequestException as error:
            raise AnkiConnectError(
                f"Não foi possível conectar ao AnkiConnect em {self._config.endpoint_url}. "
                f"Verifique se o Anki está aberto e com o add-on {ANKI_CONNECT_ADDON_CODE} instalado."
            ) from error

        if response.status_code != 200:
            raise AnkiConnectError(
                f"AnkiConnect retornou status HTTP {response.status_code} na ação '{action}'."
            )

        try:
            parsed = response.json()
        except ValueError as error:
            raise AnkiConnectError(
                f"Resposta JSON inválida do AnkiConnect na ação '{action}'."
            ) from error

        if not isinstance(parsed, dict):
            raise AnkiConnectError(f"Formato inesperado do AnkiConnect na ação '{action}'.")

        api_error = parsed.get("error")
        if api_error is not None:
            raise AnkiConnectError(f"Erro do AnkiConnect em '{action}': {api_error}")
        return parsed.get("result")
