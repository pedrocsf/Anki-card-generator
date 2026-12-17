import hashlib
from pathlib import Path

import genanki

from anki_french_cards.domain.entities.card_draft import (
    BASIC_NOTETYPE_ID,
    BASIC_NOTETYPE_NAME,
    FRENCH_DECK_ID,
    FRENCH_DECK_NAME,
    CardDraft,
)
from anki_french_cards.domain.entities.generation_request import PackageExportRequest
from anki_french_cards.domain.exceptions.card_generation_error import PackageExportError
from anki_french_cards.domain.repositories.apkg_exporter_repository import (
    ApkgExporterRepository,
)

DEFAULT_CARD_CSS = (
    ".card {\n"
    "    font-family: arial;\n"
    "    font-size: 20px;\n"
    "    text-align: center;\n"
    "    color: black;\n"
    "    background-color: white;\n"
    "}\n"
)
QUESTION_TEMPLATE = "{{Front}}"
ANSWER_TEMPLATE = "{{FrontSide}}\n\n<hr id=answer>\n\n{{Back}}"


class GenankiApkgExporterRepository(ApkgExporterRepository):
    def export_package(self, request: PackageExportRequest) -> Path:
        target_deck_name = request.deck_name.strip() or FRENCH_DECK_NAME
        target_deck_id = self._resolve_deck_id(target_deck_name)
        model = self._build_basic_model()
        deck = genanki.Deck(target_deck_id, target_deck_name)
        media_paths: list[str] = []
        seen_media: set[str] = set()

        for card in request.cards:
            deck.add_note(self._build_note(model, target_deck_name, card))
            self._collect_card_media(card, media_paths, seen_media)

        output_path = request.output_path.expanduser().resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        package = genanki.Package(deck)
        package.media_files = media_paths
        try:
            package.write_to_file(str(output_path))
        except OSError as error:
            raise PackageExportError(
                f"Falha ao gravar o pacote .apkg em '{output_path}': {error}"
            ) from error
        return output_path

    def _resolve_deck_id(self, deck_name: str) -> int:
        if deck_name == FRENCH_DECK_NAME:
            return FRENCH_DECK_ID
        digest = hashlib.sha256(deck_name.encode("utf-8")).digest()
        return int.from_bytes(digest[:7], byteorder="big") or 1

    def _build_basic_model(self) -> genanki.Model:
        return genanki.Model(
            BASIC_NOTETYPE_ID,
            BASIC_NOTETYPE_NAME,
            fields=[{"name": "Front"}, {"name": "Back"}],
            templates=[
                {
                    "name": "Card 1",
                    "qfmt": QUESTION_TEMPLATE,
                    "afmt": ANSWER_TEMPLATE,
                }
            ],
            css=DEFAULT_CARD_CSS,
        )

    def _build_note(
        self,
        model: genanki.Model,
        deck_name: str,
        card: CardDraft,
    ) -> genanki.Note:
        deterministic_guid = genanki.guid_for(
            deck_name,
            card.canonical_french.casefold(),
        )
        return genanki.Note(
            model=model,
            fields=[card.front_html, card.back_html],
            guid=deterministic_guid,
        )

    def _collect_card_media(
        self,
        card: CardDraft,
        media_paths: list[str],
        seen_media: set[str],
    ) -> None:
        for clip in card.audio_clips:
            resolved = str(clip.file_path.resolve())
            if resolved in seen_media:
                continue
            if not clip.file_path.exists():
                raise PackageExportError(
                    f"Arquivo de áudio ausente ao exportar .apkg: {clip.file_path}"
                )
            seen_media.add(resolved)
            media_paths.append(resolved)
