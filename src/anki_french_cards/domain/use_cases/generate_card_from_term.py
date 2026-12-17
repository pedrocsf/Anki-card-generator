import re

from anki_french_cards.domain.entities.audio_clip import AudioClip
from anki_french_cards.domain.entities.card_draft import (
    HIGHLIGHT_COLOR_RGB,
    MAX_EXAMPLES_PER_CARD,
    CardDraft,
)
from anki_french_cards.domain.entities.example_sentence import ExampleSentence
from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.entities.word_breakdown import WordBreakdown
from anki_french_cards.domain.exceptions.card_generation_error import (
    InvalidLexicalAnalysisError,
)
from anki_french_cards.domain.repositories.audio_synthesizer_repository import (
    AudioSynthesizerRepository,
)
from anki_french_cards.domain.repositories.lexical_generator_repository import (
    LexicalGeneratorRepository,
)

FRONT_LINE_SEPARATOR = "<br>"
BACK_LINE_SEPARATOR = "<br>\n"
BACK_EXAMPLE_SEPARATOR = "<br><br>"


class GenerateCardFromTerm:
    def __init__(
        self,
        lexical_generator: LexicalGeneratorRepository,
        audio_synthesizer: AudioSynthesizerRepository,
    ) -> None:
        self._lexical_generator = lexical_generator
        self._audio_synthesizer = audio_synthesizer

    def execute(self, raw_term: str) -> CardDraft:
        cleaned_term = raw_term.strip()
        if not cleaned_term:
            raise InvalidLexicalAnalysisError("O termo de entrada não pode ser vazio.")

        analysis = self._lexical_generator.analyze_term(cleaned_term)
        self._validate_analysis(analysis)

        if analysis.is_context_free:
            return self._build_context_free_card(analysis)
        return self._build_contextual_card(analysis)

    def _validate_analysis(self, analysis: LexicalAnalysis) -> None:
        if not analysis.canonical_french.strip():
            raise InvalidLexicalAnalysisError(
                f"Não foi possível determinar a expressão em francês para '{analysis.source_term}'."
            )
        if analysis.is_context_free and not analysis.isolated_breakdowns:
            raise InvalidLexicalAnalysisError(
                f"A expressão '{analysis.canonical_french}' não possui tradução para o verso."
            )
        if not analysis.is_context_free and not analysis.examples:
            raise InvalidLexicalAnalysisError(
                f"Nenhum exemplo contextualizado foi gerado para '{analysis.canonical_french}'."
            )

    def _build_context_free_card(self, analysis: LexicalAnalysis) -> CardDraft:
        phrase = analysis.canonical_french.strip()
        audio_clip = self._audio_synthesizer.synthesize_french(phrase)
        highlighted_phrase = self._wrap_highlight(phrase)
        front_html = f"{highlighted_phrase} [sound:{audio_clip.filename}]"
        back_html = self._format_breakdown_block(analysis.isolated_breakdowns)
        return CardDraft(
            source_term=analysis.source_term,
            canonical_french=phrase,
            front_html=front_html,
            back_html=back_html,
            audio_clips=(audio_clip,),
        )

    def _build_contextual_card(self, analysis: LexicalAnalysis) -> CardDraft:
        selected_examples = analysis.examples[:MAX_EXAMPLES_PER_CARD]
        synthesized_keys: set[str] = set()
        audio_clips: list[AudioClip] = []
        front_lines: list[str] = []
        back_blocks: list[str] = []

        for example in selected_examples:
            if not example.word_breakdowns:
                raise InvalidLexicalAnalysisError(
                    f"O exemplo '{example.sentence_fr}' não possui tradução palavra por palavra."
                )
            spoken_target = (example.highlighted_segment or analysis.canonical_french).strip()
            highlighted_line = self._highlight_sentence(example, spoken_target)
            normalized_key = spoken_target.casefold()
            if normalized_key not in synthesized_keys:
                synthesized_keys.add(normalized_key)
                clip = self._audio_synthesizer.synthesize_french(spoken_target)
                audio_clips.append(clip)
                highlighted_line = f"{highlighted_line} [sound:{clip.filename}]"
            front_lines.append(highlighted_line)
            back_blocks.append(self._format_breakdown_block(example.word_breakdowns))

        return CardDraft(
            source_term=analysis.source_term,
            canonical_french=analysis.canonical_french.strip(),
            front_html=FRONT_LINE_SEPARATOR.join(front_lines),
            back_html=BACK_EXAMPLE_SEPARATOR.join(back_blocks),
            audio_clips=tuple(audio_clips),
        )

    def _highlight_sentence(self, example: ExampleSentence, target_segment: str) -> str:
        sentence = example.sentence_fr.strip()
        if not target_segment:
            return sentence

        escaped = re.escape(target_segment)
        prefix = r"(?<!\w)" if target_segment[0].isalnum() else ""
        suffix = r"(?!\w)" if target_segment[-1].isalnum() else ""
        bounded_pattern = re.compile(f"{prefix}{escaped}{suffix}", flags=re.IGNORECASE)

        if bounded_pattern.search(sentence):
            return bounded_pattern.sub(
                lambda match: self._wrap_highlight(match.group(0)),
                sentence,
                count=1,
            )

        fallback_pattern = re.compile(escaped, flags=re.IGNORECASE)
        if fallback_pattern.search(sentence):
            return fallback_pattern.sub(
                lambda match: self._wrap_highlight(match.group(0)),
                sentence,
                count=1,
            )

        return sentence

    def _wrap_highlight(self, text: str) -> str:
        return f'<span style="color: {HIGHLIGHT_COLOR_RGB};"><strong>{text}</strong></span>'

    def _format_breakdown_block(self, breakdowns: tuple[WordBreakdown, ...]) -> str:
        formatted_lines = [self._format_single_breakdown(item) for item in breakdowns]
        return BACK_LINE_SEPARATOR.join(formatted_lines)

    def _format_single_breakdown(self, item: WordBreakdown) -> str:
        display_word = self._capitalize_initial(item.word.strip())
        grammatical_class = item.grammatical_class.strip()
        meaning = item.meaning_pt.strip()
        return f"<strong>{display_word}</strong> (<em>{grammatical_class}</em>): {meaning}"

    def _capitalize_initial(self, text: str) -> str:
        if not text:
            return text
        return text[0].upper() + text[1:]
