from dataclasses import dataclass
from pathlib import Path

from anki_french_cards.domain.entities.card_draft import FRENCH_DECK_NAME, CardDraft
from anki_french_cards.domain.entities.generation_request import (
    AnkiConnectPushRequest,
    InputTermsSource,
    PackageExportRequest,
)
from anki_french_cards.domain.exceptions.card_generation_error import (
    AnkiConnectError,
    CardGenerationError,
)
from anki_french_cards.domain.use_cases.export_anki_package import ExportAnkiPackage
from anki_french_cards.domain.use_cases.generate_card_from_term import (
    GenerateCardFromTerm,
)
from anki_french_cards.domain.use_cases.load_input_terms import LoadInputTerms
from anki_french_cards.domain.use_cases.push_cards_to_anki_connect import (
    PushCardsToAnkiConnect,
)
from anki_french_cards.presentation.views.terminal_card_generation_view import (
    CardGenerationView,
    CardProgressReport,
    PackageExportReport,
)

EXIT_SUCCESS = 0
EXIT_FAILURE = 1


@dataclass(frozen=True)
class DeliveryOptions:
    deck_name: str = FRENCH_DECK_NAME
    use_anki_connect: bool = False
    apkg_output_path: Path | None = None
    also_export_apkg: bool = False
    fallback_to_apkg: bool = True


@dataclass(frozen=True)
class GenerationCommand:
    input_source: InputTermsSource
    provider_label: str
    delivery: DeliveryOptions


@dataclass(frozen=True)
class ControllerDependencies:
    load_input_terms: LoadInputTerms
    generate_card_from_term: GenerateCardFromTerm
    export_anki_package: ExportAnkiPackage
    view: CardGenerationView
    push_to_anki_connect: PushCardsToAnkiConnect | None = None


class CardGenerationController:
    def __init__(self, dependencies: ControllerDependencies) -> None:
        self._load_input_terms = dependencies.load_input_terms
        self._generate_card_from_term = dependencies.generate_card_from_term
        self._export_anki_package = dependencies.export_anki_package
        self._push_to_anki_connect = dependencies.push_to_anki_connect
        self._view = dependencies.view

    def handle_generate(self, command: GenerationCommand) -> int:
        try:
            terms = self._load_input_terms.execute(command.input_source)
        except CardGenerationError as error:
            self._view.show_fatal_error(str(error))
            return EXIT_FAILURE

        self._view.show_start(len(terms), command.provider_label)
        generated_cards = self._generate_all_cards(terms)

        if not generated_cards:
            self._view.show_fatal_error("Nenhum cartão pôde ser gerado com sucesso.")
            return EXIT_FAILURE

        return self._deliver_cards(tuple(generated_cards), command.delivery)

    def _generate_all_cards(self, terms: list[str]) -> list[CardDraft]:
        generated_cards: list[CardDraft] = []
        total = len(terms)
        for index, term in enumerate(terms, start=1):
            try:
                card = self._generate_card_from_term.execute(term)
            except CardGenerationError as error:
                self._view.show_term_error(term, str(error))
                continue

            generated_cards.append(card)
            self._view.show_card_generated(
                CardProgressReport(
                    current_index=index,
                    total_terms=total,
                    card=card,
                )
            )
        return generated_cards

    def _deliver_cards(
        self,
        cards: tuple[CardDraft, ...],
        delivery: DeliveryOptions,
    ) -> int:
        should_write_apkg = not delivery.use_anki_connect or delivery.also_export_apkg

        if delivery.use_anki_connect:
            if self._push_to_anki_connect is None:
                self._view.show_fatal_error("Caso de uso do AnkiConnect não configurado.")
                return EXIT_FAILURE
            push_request = AnkiConnectPushRequest(
                cards=cards,
                deck_name=delivery.deck_name,
            )
            try:
                result = self._push_to_anki_connect.execute(push_request)
                self._view.show_anki_connect_pushed(result)
            except AnkiConnectError as error:
                if not delivery.fallback_to_apkg or delivery.apkg_output_path is None:
                    self._view.show_fatal_error(str(error))
                    return EXIT_FAILURE
                self._view.show_anki_connect_fallback(str(error))
                should_write_apkg = True

        if should_write_apkg:
            if delivery.apkg_output_path is None:
                self._view.show_fatal_error("Caminho de saída .apkg não informado.")
                return EXIT_FAILURE
            return self._export_apkg(cards, delivery.apkg_output_path, delivery.deck_name)

        return EXIT_SUCCESS

    def _export_apkg(
        self,
        cards: tuple[CardDraft, ...],
        output_path: Path,
        deck_name: str,
    ) -> int:
        export_request = PackageExportRequest(
            cards=cards,
            output_path=output_path,
            deck_name=deck_name,
        )
        try:
            exported_path = self._export_anki_package.execute(export_request)
        except CardGenerationError as error:
            self._view.show_fatal_error(str(error))
            return EXIT_FAILURE

        self._view.show_package_exported(
            PackageExportReport(
                output_path=exported_path,
                card_count=len(cards),
                deck_name=deck_name,
            )
        )
        return EXIT_SUCCESS
