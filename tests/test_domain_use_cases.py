from pathlib import Path

import pytest

from anki_french_cards.domain.entities.audio_clip import AudioClip
from anki_french_cards.domain.entities.card_draft import HIGHLIGHT_COLOR_RGB
from anki_french_cards.domain.entities.example_sentence import ExampleSentence
from anki_french_cards.domain.entities.generation_request import (
    InputTermsSource,
    PackageExportRequest,
)
from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.entities.word_breakdown import WordBreakdown
from anki_french_cards.domain.exceptions.card_generation_error import (
    EmptyTermListError,
    PackageExportError,
)
from anki_french_cards.domain.repositories.apkg_exporter_repository import (
    ApkgExporterRepository,
)
from anki_french_cards.domain.repositories.audio_synthesizer_repository import (
    AudioSynthesizerRepository,
)
from anki_french_cards.domain.repositories.lexical_generator_repository import (
    LexicalGeneratorRepository,
)
from anki_french_cards.domain.repositories.term_reader_repository import (
    TermReaderRepository,
)
from anki_french_cards.domain.use_cases.export_anki_package import ExportAnkiPackage
from anki_french_cards.domain.use_cases.generate_card_from_term import (
    GenerateCardFromTerm,
)
from anki_french_cards.domain.use_cases.load_input_terms import LoadInputTerms


class StubTermReader(TermReaderRepository):
    def __init__(self, lines: list[str]) -> None:
        self._lines = lines

    def read_terms(self, file_path: Path) -> list[str]:
        return list(self._lines)


class StubLexicalGenerator(LexicalGeneratorRepository):
    def __init__(self, analysis: LexicalAnalysis) -> None:
        self._analysis = analysis

    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        return self._analysis


class StubAudioSynthesizer(AudioSynthesizerRepository):
    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir
        self.calls: list[str] = []

    def synthesize_french(self, text_fr: str) -> AudioClip:
        self.calls.append(text_fr)
        slug = text_fr.casefold().replace(" ", "_").replace("!", "")
        filename = f"google-{slug}.mp3"
        path = self._base_dir / filename
        path.write_bytes(b"ID3-fake-mp3")
        return AudioClip(spoken_text=text_fr, filename=filename, file_path=path)


class StubApkgExporter(ApkgExporterRepository):
    def export_package(self, request: PackageExportRequest) -> Path:
        return request.output_path


def test_load_input_terms_deduplicates_preserving_order(tmp_path: Path) -> None:
    reader = StubTermReader(["custo", "  Comme ça !  ", "CUSTO"])
    use_case = LoadInputTerms(reader)
    source = InputTermsSource(
        inline_terms=("mettre en place", "comme ça !"),
        file_path=tmp_path / "terms.txt",
    )

    result = use_case.execute(source)

    assert result == ["custo", "Comme ça !", "mettre en place"]


def test_load_input_terms_raises_when_empty() -> None:
    reader = StubTermReader([])
    use_case = LoadInputTerms(reader)

    with pytest.raises(EmptyTermListError):
        use_case.execute(InputTermsSource(inline_terms=("   ", "")))


def test_generate_card_limits_to_three_examples_and_keeps_repeated_words(
    tmp_path: Path,
) -> None:
    examples = (
        ExampleSentence(
            sentence_fr="Le chat regarde le chien.",
            highlighted_segment="regarde",
            word_breakdowns=(
                WordBreakdown("le", "artigo definido masculino", "o"),
                WordBreakdown("chat", "substantivo masculino", "gato"),
                WordBreakdown("regarde", "verbo", "olha"),
                WordBreakdown("le", "artigo definido masculino", "o"),
                WordBreakdown("chien", "substantivo masculino", "cachorro"),
            ),
        ),
        ExampleSentence(
            sentence_fr="Cela ne me regarde pas.",
            highlighted_segment="regarde",
            word_breakdowns=(
                WordBreakdown("cela", "pronome demonstrativo", "isso"),
                WordBreakdown("ne", "advérbio de negação", "não"),
                WordBreakdown("me", "pronome pessoal", "me"),
                WordBreakdown("regarde", "verbo", "diz respeito"),
                WordBreakdown("pas", "advérbio de negação", "não"),
            ),
        ),
        ExampleSentence(
            sentence_fr="La fenêtre regarde la mer.",
            highlighted_segment="regarde",
            word_breakdowns=(
                WordBreakdown("la", "artigo definido feminino", "a"),
                WordBreakdown("fenêtre", "substantivo feminino", "janela"),
                WordBreakdown("regarde", "verbo", "dá para"),
                WordBreakdown("la", "artigo definido feminino", "a"),
                WordBreakdown("mer", "substantivo feminino", "mar"),
            ),
        ),
        ExampleSentence(
            sentence_fr="Quatrième usage ignoré.",
            highlighted_segment="ignoré",
            word_breakdowns=(WordBreakdown("quatrième", "adjetivo", "quarto"),),
        ),
    )
    analysis = LexicalAnalysis(
        source_term="olhar",
        canonical_french="regarder",
        is_context_free=False,
        examples=examples,
        isolated_breakdowns=(),
    )
    audio_stub = StubAudioSynthesizer(tmp_path)
    use_case = GenerateCardFromTerm(StubLexicalGenerator(analysis), audio_stub)

    card = use_case.execute("olhar")

    front_parts = card.front_html.split("<br>")
    assert len(front_parts) == 3
    assert f'<span style="color: {HIGHLIGHT_COLOR_RGB};"><strong>regarde</strong></span>' in front_parts[0]
    assert audio_stub.calls == ["regarde"]
    assert len(card.audio_clips) == 1

    back_blocks = card.back_html.split("<br><br>")
    assert len(back_blocks) == 3
    first_block_lines = back_blocks[0].split("<br>\n")
    assert len(first_block_lines) == 5
    assert first_block_lines[0] == "<strong>Le</strong> (<em>artigo definido masculino</em>): o"
    assert first_block_lines[3] == "<strong>Le</strong> (<em>artigo definido masculino</em>): o"


def test_generate_context_free_card_without_example_sentence(tmp_path: Path) -> None:
    analysis = LexicalAnalysis(
        source_term="Comme ça !",
        canonical_french="Comme ça !",
        is_context_free=True,
        examples=(),
        isolated_breakdowns=(
            WordBreakdown("Comme ça !", "expressão idiomática", "assim!; desse jeito!"),
        ),
    )
    audio_stub = StubAudioSynthesizer(tmp_path)
    use_case = GenerateCardFromTerm(StubLexicalGenerator(analysis), audio_stub)

    card = use_case.execute("Comme ça !")

    assert card.front_html == (
        f'<span style="color: {HIGHLIGHT_COLOR_RGB};"><strong>Comme ça !</strong></span> '
        "[sound:google-comme_ça_.mp3]"
    )
    assert card.back_html == "<strong>Comme ça !</strong> (<em>expressão idiomática</em>): assim!; desse jeito!"


def test_export_package_rejects_empty_cards(tmp_path: Path) -> None:
    use_case = ExportAnkiPackage(StubApkgExporter())
    with pytest.raises(PackageExportError):
        use_case.execute(PackageExportRequest(cards=(), output_path=tmp_path / "out.apkg"))
