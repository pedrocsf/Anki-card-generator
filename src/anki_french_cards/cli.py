import argparse
import os
import sys
import tempfile
from pathlib import Path

from anki_french_cards.data.lexical_providers.claude_lexical_provider import (
    DEFAULT_CLAUDE_MODEL,
    ClaudeLexicalProvider,
    ClaudeProviderConfig,
)
from anki_french_cards.data.lexical_providers.fallback_lexical_provider import (
    FallbackLexicalProvider,
)
from anki_french_cards.data.lexical_providers.gemini_lexical_provider import (
    DEFAULT_GEMINI_MODEL,
    GeminiLexicalProvider,
    GeminiProviderConfig,
)
from anki_french_cards.data.lexical_providers.google_translate_lexical_provider import (
    GoogleTranslateLexicalProvider,
)
from anki_french_cards.data.lexical_providers.prebuilt_json_lexical_provider import (
    AGENT_JSON_SCHEMA_EXAMPLE,
    PrebuiltJsonLexicalProvider,
)
from anki_french_cards.data.repositories.file_term_reader_repository import (
    FileTermReaderRepository,
)
from anki_french_cards.data.repositories.genanki_apkg_exporter_repository import (
    GenankiApkgExporterRepository,
)
from anki_french_cards.data.repositories.google_tts_audio_repository import (
    GoogleTtsAudioRepository,
)
from anki_french_cards.data.repositories.http_anki_connect_repository import (
    DEFAULT_ANKI_CONNECT_URL,
    AnkiConnectConfig,
    HttpAnkiConnectRepository,
)
from anki_french_cards.domain.entities.card_draft import FRENCH_DECK_NAME
from anki_french_cards.domain.entities.generation_request import InputTermsSource
from anki_french_cards.domain.exceptions.card_generation_error import CardGenerationError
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
    EXIT_FAILURE,
    EXIT_SUCCESS,
    CardGenerationController,
    ControllerDependencies,
    DeliveryOptions,
    GenerationCommand,
)
from anki_french_cards.presentation.views.terminal_card_generation_view import (
    TerminalCardGenerationView,
)

PROVIDER_GOOGLE = "google"
PROVIDER_GEMINI = "gemini"
PROVIDER_CLAUDE = "claude"
PROVIDER_JSON = "json"
DEFAULT_OUTPUT_FILENAME = "francais_cards.apkg"


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="anki-fr",
        description="Gera cartões do Anki (via .apkg ou AnkiConnect) a partir de palavras/expressões em PT-BR, Francês ou JSON estruturado por agente.",
    )
    parser.add_argument(
        "terms",
        nargs="*",
        help="Palavras/expressões em PT-BR ou Francês (ou caminho de um arquivo .txt).",
    )
    parser.add_argument(
        "-f",
        "--file",
        dest="file_path",
        type=Path,
        default=None,
        help="Arquivo .txt com uma palavra ou expressão por linha.",
    )
    parser.add_argument(
        "--from-json",
        dest="from_json_path",
        type=Path,
        default=None,
        help="Arquivo JSON estruturado gerado por agente (Claude/Gemini), dispensando chave de API.",
    )
    parser.add_argument(
        "--print-json-schema",
        action="store_true",
        help="Exibe o exemplo de JSON aceito por --from-json e encerra.",
    )
    parser.add_argument(
        "-d",
        "--deck",
        dest="deck_name",
        default=FRENCH_DECK_NAME,
        help=f"Nome do baralho de destino no Anki (padrão: {FRENCH_DECK_NAME}).",
    )
    parser.add_argument(
        "--anki-connect",
        action="store_true",
        help="Envia cartões e áudios direto para o Anki aberto via AnkiConnect.",
    )
    parser.add_argument(
        "--anki-connect-url",
        default=DEFAULT_ANKI_CONNECT_URL,
        help=f"URL do AnkiConnect (padrão: {DEFAULT_ANKI_CONNECT_URL}).",
    )
    parser.add_argument(
        "--no-apkg-fallback",
        action="store_true",
        help="Desativa o fallback automático para arquivo .apkg caso o AnkiConnect esteja indisponível.",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        type=Path,
        default=None,
        help=f"Caminho do arquivo .apkg gerado (padrão: {DEFAULT_OUTPUT_FILENAME}).",
    )
    parser.add_argument(
        "-p",
        "--provider",
        choices=(PROVIDER_GOOGLE, PROVIDER_GEMINI, PROVIDER_CLAUDE),
        default=PROVIDER_GOOGLE,
        help="Provedor principal para geração lexical quando --from-json não é usado.",
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="Oculta a pré-visualização da frente e do verso no terminal.",
    )
    return parser


def load_dotenv_file(dotenv_path: Path) -> None:
    if not dotenv_path.is_file():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        clean_key = key.strip()
        clean_value = value.strip().strip("'\"")
        if clean_key and clean_key not in os.environ and clean_value:
            os.environ[clean_key] = clean_value


def resolve_input_source(
    positional_terms: list[str],
    explicit_file: Path | None,
    json_terms: tuple[str, ...] = (),
) -> InputTermsSource:
    if json_terms and not positional_terms and explicit_file is None:
        return InputTermsSource(inline_terms=json_terms, file_path=None)

    if explicit_file is not None:
        return InputTermsSource(
            inline_terms=tuple(positional_terms),
            file_path=explicit_file,
        )

    if len(positional_terms) == 1:
        candidate_path = Path(positional_terms[0])
        if candidate_path.suffix.casefold() == ".txt" and candidate_path.is_file():
            return InputTermsSource(inline_terms=(), file_path=candidate_path)

    return InputTermsSource(inline_terms=tuple(positional_terms), file_path=None)


def build_lexical_provider(selected_provider: str) -> LexicalGeneratorRepository:
    google_provider = GoogleTranslateLexicalProvider()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    gemini_model = (
        os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    )
    claude_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    claude_model = (
        os.environ.get("ANTHROPIC_MODEL", DEFAULT_CLAUDE_MODEL).strip() or DEFAULT_CLAUDE_MODEL
    )

    optional_gemini = (
        GeminiLexicalProvider(GeminiProviderConfig(api_key=gemini_key, model_name=gemini_model))
        if gemini_key
        else None
    )
    optional_claude = (
        ClaudeLexicalProvider(ClaudeProviderConfig(api_key=claude_key, model_name=claude_model))
        if claude_key
        else None
    )

    ordered: list[LexicalGeneratorRepository] = []
    if selected_provider == PROVIDER_GEMINI:
        ordered.append(
            optional_gemini
            or GeminiLexicalProvider(
                GeminiProviderConfig(api_key=gemini_key, model_name=gemini_model)
            )
        )
        if optional_claude is not None:
            ordered.append(optional_claude)
        ordered.append(google_provider)
    elif selected_provider == PROVIDER_CLAUDE:
        ordered.append(
            optional_claude
            or ClaudeLexicalProvider(
                ClaudeProviderConfig(api_key=claude_key, model_name=claude_model)
            )
        )
        if optional_gemini is not None:
            ordered.append(optional_gemini)
        ordered.append(google_provider)
    else:
        ordered.append(google_provider)
        if optional_gemini is not None:
            ordered.append(optional_gemini)
        if optional_claude is not None:
            ordered.append(optional_claude)

    return FallbackLexicalProvider(tuple(ordered))


def run_cli(argv: list[str] | None = None) -> int:
    load_dotenv_file(Path.cwd() / ".env")
    parser = build_argument_parser()
    parsed_args = parser.parse_args(argv)

    if parsed_args.print_json_schema:
        sys.stdout.write(f"{AGENT_JSON_SCHEMA_EXAMPLE}\n")
        return EXIT_SUCCESS

    view = TerminalCardGenerationView(show_preview=not parsed_args.no_preview)
    json_terms: tuple[str, ...] = ()
    provider_label = parsed_args.provider

    if parsed_args.from_json_path is not None:
        try:
            json_provider = PrebuiltJsonLexicalProvider.from_json_file(
                parsed_args.from_json_path
            )
        except CardGenerationError as error:
            view.show_fatal_error(str(error))
            return EXIT_FAILURE
        lexical_provider: LexicalGeneratorRepository = json_provider
        json_terms = json_provider.ordered_terms
        provider_label = PROVIDER_JSON
    else:
        lexical_provider = build_lexical_provider(parsed_args.provider)

    input_source = resolve_input_source(
        parsed_args.terms,
        parsed_args.file_path,
        json_terms,
    )
    explicit_output_given = parsed_args.output_path is not None
    effective_output = parsed_args.output_path or Path(DEFAULT_OUTPUT_FILENAME)

    delivery = DeliveryOptions(
        deck_name=parsed_args.deck_name,
        use_anki_connect=parsed_args.anki_connect,
        apkg_output_path=effective_output,
        also_export_apkg=explicit_output_given,
        fallback_to_apkg=not parsed_args.no_apkg_fallback,
    )

    anki_connect_repo = HttpAnkiConnectRepository(
        AnkiConnectConfig(endpoint_url=parsed_args.anki_connect_url)
    )
    term_reader = FileTermReaderRepository()
    apkg_exporter = GenankiApkgExporterRepository()

    with tempfile.TemporaryDirectory(prefix="anki_fr_media_") as temp_media_dir:
        audio_repository = GoogleTtsAudioRepository(Path(temp_media_dir))
        dependencies = ControllerDependencies(
            load_input_terms=LoadInputTerms(term_reader),
            generate_card_from_term=GenerateCardFromTerm(
                lexical_generator=lexical_provider,
                audio_synthesizer=audio_repository,
            ),
            export_anki_package=ExportAnkiPackage(apkg_exporter),
            push_to_anki_connect=PushCardsToAnkiConnect(anki_connect_repo),
            view=view,
        )
        controller = CardGenerationController(dependencies)
        command = GenerationCommand(
            input_source=input_source,
            provider_label=provider_label,
            delivery=delivery,
        )
        return controller.handle_generate(command)


def main() -> None:
    sys.exit(run_cli())


if __name__ == "__main__":
    main()
