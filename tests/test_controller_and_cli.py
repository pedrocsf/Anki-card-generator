import io
import json
from pathlib import Path

from anki_french_cards.cli import resolve_input_source
from anki_french_cards.data.lexical_providers.prebuilt_json_lexical_provider import (
    PrebuiltJsonLexicalProvider,
)
from anki_french_cards.data.repositories.file_term_reader_repository import (
    FileTermReaderRepository,
)
from anki_french_cards.data.repositories.genanki_apkg_exporter_repository import (
    GenankiApkgExporterRepository,
)
from anki_french_cards.domain.entities.audio_clip import AudioClip
from anki_french_cards.domain.entities.generation_request import (
    AnkiConnectPushRequest,
    AnkiConnectPushResult,
)
from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.entities.word_breakdown import WordBreakdown
from anki_french_cards.domain.exceptions.card_generation_error import AnkiConnectError
from anki_french_cards.domain.repositories.anki_connect_repository import (
    AnkiConnectRepository,
)
from anki_french_cards.domain.repositories.audio_synthesizer_repository import (
    AudioSynthesizerRepository,
)
from anki_french_cards.domain.repositories.lexical_generator_repository import (
    LexicalGeneratorRepository,
)
from anki_french_cards.domain.use_cases.export_anki_package import ExportAnkiPackage
from anki_french_cards.domain.use_cases.generate_card_from_term import (
    GenerateCardFromTerm,
)
from anki_french_cards.domain.use_cases.load_input_terms import LoadInputTerms
from anki_french_cards.domain.use_cases.push_cards_to_anki_connect import (
    PushCardsToAnkiConnect,
)
from anki_french_cards.presentation.controllers.card_generation_controller import (
    CardGenerationController,
    ControllerDependencies,
    DeliveryOptions,
    GenerationCommand,
)
from anki_french_cards.presentation.views.terminal_card_generation_view import (
    TerminalCardGenerationView,
)


class FakeLexicalRepo(LexicalGeneratorRepository):
    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        return LexicalAnalysis(
            source_term=raw_term,
            canonical_french="Comme ça !",
            is_context_free=True,
            examples=(),
            isolated_breakdowns=(
                WordBreakdown("Comme ça !", "expressão idiomática", "assim!"),
            ),
        )


class FakeAudioRepo(AudioSynthesizerRepository):
    def __init__(self, tmp_dir: Path) -> None:
        self._tmp_dir = tmp_dir

    def synthesize_french(self, text_fr: str) -> AudioClip:
        mp3 = self._tmp_dir / "google-test.mp3"
        mp3.write_bytes(b"ID3")
        return AudioClip(spoken_text=text_fr, filename=mp3.name, file_path=mp3)


class FakeAnkiConnectSuccessRepo(AnkiConnectRepository):
    def __init__(self) -> None:
        self.received_decks: list[str] = []

    def push_cards(self, request: AnkiConnectPushRequest) -> AnkiConnectPushResult:
        self.received_decks.append(request.deck_name)
        return AnkiConnectPushResult(
            deck_name=request.deck_name,
            added_count=len(request.cards),
            skipped_duplicates_count=0,
        )


class FakeAnkiConnectOfflineRepo(AnkiConnectRepository):
    def push_cards(self, request: AnkiConnectPushRequest) -> AnkiConnectPushResult:
        raise AnkiConnectError("Anki fechado")


def test_resolve_input_source_detects_txt_positional_file(tmp_path: Path) -> None:
    txt_file = tmp_path / "palavras.txt"
    txt_file.write_text("coût\n", encoding="utf-8")

    source = resolve_input_source([str(txt_file)], None)

    assert source.file_path == txt_file
    assert source.inline_terms == ()


def test_controller_end_to_end_exports_apkg_and_renders_view(tmp_path: Path) -> None:
    txt_file = tmp_path / "anotacoes.txt"
    txt_file.write_text("Comme ça !\n", encoding="utf-8")
    out_apkg = tmp_path / "saida.apkg"

    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    view = TerminalCardGenerationView(
        show_preview=True,
        stdout_stream=stdout_buf,
        stderr_stream=stderr_buf,
    )
    dependencies = ControllerDependencies(
        load_input_terms=LoadInputTerms(FileTermReaderRepository()),
        generate_card_from_term=GenerateCardFromTerm(
            FakeLexicalRepo(),
            FakeAudioRepo(tmp_path),
        ),
        export_anki_package=ExportAnkiPackage(GenankiApkgExporterRepository()),
        view=view,
    )
    controller = CardGenerationController(dependencies)
    command = GenerationCommand(
        input_source=resolve_input_source([str(txt_file)], None),
        provider_label="google",
        delivery=DeliveryOptions(
            deck_name="Français",
            use_anki_connect=False,
            apkg_output_path=out_apkg,
        ),
    )

    exit_code = controller.handle_generate(command)

    assert exit_code == 0
    assert out_apkg.is_file()
    output_text = stdout_buf.getvalue()
    assert "Comme ça !" in output_text
    assert "Français" in output_text
    assert stderr_buf.getvalue() == ""


def test_controller_pushes_via_anki_connect_to_custom_deck_from_agent_json(
    tmp_path: Path,
) -> None:
    agent_json = tmp_path / "agent_cards.json"
    agent_json.write_text(
        json.dumps(
            [
                {
                    "source_term": "custo",
                    "canonical_french": "coût",
                    "is_context_free": False,
                    "examples": [
                        {
                            "sentence_fr": "Le coût est bas.",
                            "highlighted_segment": "coût",
                            "word_breakdowns": [
                                {
                                    "word": "Le",
                                    "grammatical_class": "artigo definido masculino",
                                    "meaning_pt": "o",
                                },
                                {
                                    "word": "Coût",
                                    "grammatical_class": "substantivo masculino",
                                    "meaning_pt": "custo",
                                },
                                {
                                    "word": "Est",
                                    "grammatical_class": "verbo irregular — infinitivo: être",
                                    "meaning_pt": "é",
                                },
                                {
                                    "word": "Bas",
                                    "grammatical_class": "adjetivo",
                                    "meaning_pt": "baixo",
                                },
                            ],
                        }
                    ],
                    "isolated_breakdowns": [],
                }
            ]
        ),
        encoding="utf-8",
    )
    json_provider = PrebuiltJsonLexicalProvider.from_json_file(agent_json)
    anki_repo = FakeAnkiConnectSuccessRepo()
    stdout_buf = io.StringIO()
    view = TerminalCardGenerationView(show_preview=False, stdout_stream=stdout_buf)

    dependencies = ControllerDependencies(
        load_input_terms=LoadInputTerms(FileTermReaderRepository()),
        generate_card_from_term=GenerateCardFromTerm(
            json_provider,
            FakeAudioRepo(tmp_path),
        ),
        export_anki_package=ExportAnkiPackage(GenankiApkgExporterRepository()),
        push_to_anki_connect=PushCardsToAnkiConnect(anki_repo),
        view=view,
    )
    controller = CardGenerationController(dependencies)
    unused_apkg = tmp_path / "nao_deve_criar.apkg"
    command = GenerationCommand(
        input_source=resolve_input_source([], None, json_provider.ordered_terms),
        provider_label="json",
        delivery=DeliveryOptions(
            deck_name="Français - Vocab",
            use_anki_connect=True,
            apkg_output_path=unused_apkg,
            also_export_apkg=False,
        ),
    )

    exit_code = controller.handle_generate(command)

    assert exit_code == 0
    assert anki_repo.received_decks == ["Français - Vocab"]
    assert not unused_apkg.exists()
    assert "AnkiConnect -> baralho 'Français - Vocab': 1 adicionada(s)." in stdout_buf.getvalue()


def test_controller_falls_back_to_apkg_when_anki_connect_is_offline(
    tmp_path: Path,
) -> None:
    fallback_apkg = tmp_path / "fallback.apkg"
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    view = TerminalCardGenerationView(
        show_preview=False,
        stdout_stream=stdout_buf,
        stderr_stream=stderr_buf,
    )
    dependencies = ControllerDependencies(
        load_input_terms=LoadInputTerms(FileTermReaderRepository()),
        generate_card_from_term=GenerateCardFromTerm(
            FakeLexicalRepo(),
            FakeAudioRepo(tmp_path),
        ),
        export_anki_package=ExportAnkiPackage(GenankiApkgExporterRepository()),
        push_to_anki_connect=PushCardsToAnkiConnect(FakeAnkiConnectOfflineRepo()),
        view=view,
    )
    controller = CardGenerationController(dependencies)
    command = GenerationCommand(
        input_source=resolve_input_source(["Comme ça !"], None),
        provider_label="google",
        delivery=DeliveryOptions(
            deck_name="Meu Baralho",
            use_anki_connect=True,
            apkg_output_path=fallback_apkg,
            fallback_to_apkg=True,
        ),
    )

    exit_code = controller.handle_generate(command)

    assert exit_code == 0
    assert fallback_apkg.is_file()
    assert "Salvando pacote .apkg local como fallback" in stderr_buf.getvalue()
    assert "Meu Baralho" in stdout_buf.getvalue()
