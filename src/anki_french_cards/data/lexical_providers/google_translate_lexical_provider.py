import html
import re
from dataclasses import dataclass

import requests

from anki_french_cards.data.lexical_providers.french_grammar_catalog import (
    FUNCTIONAL_LEXICON,
    POS_TRANSLATIONS_PT,
    is_context_free_expression,
    tokenize_french_sentence,
)
from anki_french_cards.data.models.lexical_entry_dto import LexicalEntryDto
from anki_french_cards.domain.entities.card_draft import MAX_EXAMPLES_PER_CARD
from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.exceptions.card_generation_error import LexicalProviderError
from anki_french_cards.domain.repositories.lexical_generator_repository import (
    LexicalGeneratorRepository,
)

GOOGLE_TRANSLATE_ENDPOINT = "https://translate.googleapis.com/translate_a/single"
TATOEBA_SEARCH_ENDPOINT = "https://tatoeba.org/pt-br/api_v0/search"
DEFAULT_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
DEFAULT_TIMEOUT_SECONDS = 12.0
MIN_SECONDARY_SENSE_SCORE = 0.025
MIN_SENTENCE_WORDS = 4
MAX_SENTENCE_WORDS = 13
MAX_MEANINGS_PER_WORD = 2
DICTIONARY_ABBREVIATIONS = ("qqn", "qqch", "qch", ";")


@dataclass
class SenseCluster:
    pos_pt: str
    pivot_words_en: list[str]
    meanings_pt: list[str]
    co_synonyms_fr: set[str]
    top_score: float


@dataclass(frozen=True)
class CandidateSentence:
    sentence_fr: str
    highlighted_segment: str
    translation_pt: str


class GoogleTranslateLexicalProvider(LexicalGeneratorRepository):
    def __init__(
        self,
        http_session: requests.Session | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._http_session = http_session or requests.Session()
        self._timeout_seconds = timeout_seconds
        self._word_cache: dict[str, tuple[str, str]] = {}

    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        cleaned_term = raw_term.strip()
        canonical_french, fr_payload = self._resolve_french_term(cleaned_term)

        if self._should_be_context_free(canonical_french, fr_payload):
            dto = self._build_context_free_dto(cleaned_term, canonical_french, fr_payload)
            return dto.to_domain()

        senses = self._extract_ordered_senses(canonical_french, fr_payload)
        allow_verb_inflection = any(s.pos_pt.startswith("verbo") for s in senses)
        candidates = self._collect_candidate_sentences(
            canonical_french,
            fr_payload,
            allow_verb_inflection,
        )
        chosen_examples = self._pair_senses_with_sentences(
            canonical_french,
            senses,
            candidates,
        )

        dto = LexicalEntryDto(
            source_term=cleaned_term,
            canonical_french=canonical_french,
            is_context_free=False,
            examples=chosen_examples,
            isolated_breakdowns=[],
        )
        return dto.to_domain()

    def _resolve_french_term(
        self,
        cleaned_term: str,
    ) -> tuple[str, dict[str, object]]:
        if is_context_free_expression(cleaned_term):
            fr_payload = self._query_google_translate("fr", "pt", cleaned_term)
            return cleaned_term, fr_payload

        fr_check = self._query_google_translate("fr", "pt", cleaned_term)
        pt_check = self._query_google_translate("pt", "fr", cleaned_term)

        in_fr_lexicon = bool(fr_check.get("definitions") or fr_check.get("dict"))
        in_pt_lexicon = bool(pt_check.get("definitions") or pt_check.get("dict"))

        if in_fr_lexicon and not in_pt_lexicon:
            return cleaned_term, fr_check

        if in_pt_lexicon and not in_fr_lexicon:
            translated_fr = self._extract_primary_translation(pt_check) or cleaned_term
            return translated_fr, self._query_google_translate("fr", "pt", translated_fr)

        fr_to_pt_text = self._extract_primary_translation(fr_check)
        pt_to_fr_text = self._extract_primary_translation(pt_check)
        term_lower = cleaned_term.casefold()

        if fr_to_pt_text.casefold() != term_lower and pt_to_fr_text.casefold() == term_lower:
            return cleaned_term, fr_check

        if pt_to_fr_text and pt_to_fr_text.casefold() != term_lower:
            return pt_to_fr_text, self._query_google_translate("fr", "pt", pt_to_fr_text)

        return cleaned_term, fr_check

    def _should_be_context_free(
        self,
        canonical_french: str,
        fr_payload: dict[str, object],
    ) -> bool:
        if is_context_free_expression(canonical_french):
            return True
        pos_set = self._collect_defined_pos(fr_payload)
        return pos_set == {"interjeição"}

    def _collect_defined_pos(self, payload: dict[str, object]) -> set[str]:
        found: set[str] = set()
        for field_name in ("dict", "definitions"):
            groups = payload.get(field_name)
            if not isinstance(groups, list):
                continue
            for group in groups:
                if not isinstance(group, dict):
                    continue
                raw_pos = str(group.get("pos", "")).strip().casefold()
                if raw_pos:
                    found.add(POS_TRANSLATIONS_PT.get(raw_pos, raw_pos))
        return found

    def _build_context_free_dto(
        self,
        source_term: str,
        canonical_french: str,
        fr_payload: dict[str, object],
    ) -> LexicalEntryDto:
        meaning_pt = self._normalize_punctuation_spacing(
            self._extract_top_meanings(fr_payload).lower()
        )
        pos_label = (
            "expressão idiomática"
            if is_context_free_expression(canonical_french)
            else self._extract_detailed_pos(canonical_french, fr_payload)
        )
        return LexicalEntryDto(
            source_term=source_term,
            canonical_french=canonical_french,
            is_context_free=True,
            examples=[],
            isolated_breakdowns=[
                {
                    "word": canonical_french,
                    "grammatical_class": pos_label,
                    "meaning_pt": meaning_pt,
                }
            ],
        )

    def _extract_ordered_senses(
        self,
        canonical_french: str,
        fr_payload: dict[str, object],
    ) -> list[SenseCluster]:
        direct_clusters = self._clusters_from_dict_payload(canonical_french, fr_payload, is_pt=True)
        if direct_clusters:
            return direct_clusters[:MAX_EXAMPLES_PER_CARD]

        en_payload = self._query_google_translate("fr", "en", canonical_french)
        pivot_clusters = self._clusters_from_dict_payload(canonical_french, en_payload, is_pt=False)
        if pivot_clusters:
            selected = pivot_clusters[:MAX_EXAMPLES_PER_CARD]
            self._populate_pt_meanings_for_pivots(canonical_french, fr_payload, selected)
            return selected

        fallback_meaning = self._normalize_punctuation_spacing(
            self._extract_top_meanings(fr_payload).lower()
        )
        fallback_pos = self._extract_detailed_pos(canonical_french, fr_payload)
        return [
            SenseCluster(
                pos_pt=fallback_pos,
                pivot_words_en=[],
                meanings_pt=[fallback_meaning],
                co_synonyms_fr=set(),
                top_score=1.0,
            )
        ]

    def _clusters_from_dict_payload(
        self,
        canonical_french: str,
        payload: dict[str, object],
        is_pt: bool,
    ) -> list[SenseCluster]:
        raw_dict = payload.get("dict")
        if not isinstance(raw_dict, list) or not raw_dict:
            return []

        target_key = canonical_french.casefold()
        raw_entries: list[tuple[float, str, str, set[str]]] = []

        for group in raw_dict:
            if not isinstance(group, dict):
                continue
            raw_pos = str(group.get("pos", "")).strip().casefold()
            pos_pt = POS_TRANSLATIONS_PT.get(raw_pos, raw_pos or "expressão")
            entries = group.get("entry", [])
            if not isinstance(entries, list):
                continue
            for index, item in enumerate(entries):
                if not isinstance(item, dict):
                    continue
                gloss_word = str(item.get("word", "")).strip()
                if not gloss_word:
                    continue
                raw_score = item.get("score")
                score = (
                    float(raw_score)
                    if isinstance(raw_score, (int, float))
                    else 0.05 / (index + 1)
                )
                reverses = item.get("reverse_translation", [])
                co_syns = {
                    str(rev).strip().casefold()
                    for rev in (reverses if isinstance(reverses, list) else [])
                    if str(rev).strip().casefold() != target_key
                }
                raw_entries.append((score, pos_pt, gloss_word, co_syns))

        raw_entries.sort(key=lambda item: item[0], reverse=True)
        clusters: list[SenseCluster] = []

        for score, pos_pt, gloss_word, co_syns in raw_entries:
            if clusters and score < MIN_SECONDARY_SENSE_SCORE:
                continue
            matched = self._find_matching_cluster(clusters, pos_pt, co_syns)
            if matched is not None:
                target_list = matched.meanings_pt if is_pt else matched.pivot_words_en
                if (
                    gloss_word.casefold() not in {w.casefold() for w in target_list}
                    and len(target_list) < MAX_MEANINGS_PER_WORD
                ):
                    target_list.append(gloss_word)
                matched.co_synonyms_fr.update(co_syns)
                continue

            clusters.append(
                SenseCluster(
                    pos_pt=pos_pt,
                    pivot_words_en=[] if is_pt else [gloss_word],
                    meanings_pt=[gloss_word] if is_pt else [],
                    co_synonyms_fr=set(co_syns),
                    top_score=score,
                )
            )

        clusters.sort(key=lambda cluster: cluster.top_score, reverse=True)
        return clusters

    def _populate_pt_meanings_for_pivots(
        self,
        canonical_french: str,
        fr_payload: dict[str, object],
        clusters: list[SenseCluster],
    ) -> None:
        if len(clusters) == 1:
            single_cluster = clusters[0]
            single_cluster.pos_pt = self._enrich_pos_with_base_form(
                single_cluster.pos_pt,
                canonical_french,
                fr_payload,
            )
            single_cluster.meanings_pt = [
                self._normalize_punctuation_spacing(
                    self._extract_top_meanings(fr_payload).lower()
                )
            ]
            return

        for cluster in clusters:
            cluster.pos_pt = self._enrich_pos_with_base_form(
                cluster.pos_pt,
                canonical_french,
                fr_payload,
            )
            translated_meanings: list[str] = []
            for en_word in cluster.pivot_words_en[:MAX_MEANINGS_PER_WORD]:
                query_en = f"to {en_word}" if cluster.pos_pt.startswith("verbo") else en_word
                en_to_pt = self._query_google_translate("en", "pt", query_en)
                pt_text = self._normalize_punctuation_spacing(
                    self._extract_primary_translation(en_to_pt).strip().lower()
                )
                if pt_text and pt_text not in translated_meanings:
                    translated_meanings.append(pt_text)
            cluster.meanings_pt = translated_meanings or [
                self._extract_top_meanings(fr_payload).lower()
            ]

    def _find_matching_cluster(
        self,
        clusters: list[SenseCluster],
        pos_pt: str,
        co_syns: set[str],
    ) -> SenseCluster | None:
        for cluster in clusters:
            if cluster.pos_pt != pos_pt:
                continue
            if not co_syns or not cluster.co_synonyms_fr:
                return cluster
            if cluster.co_synonyms_fr.intersection(co_syns):
                return cluster
        return None

    def _collect_candidate_sentences(
        self,
        canonical_french: str,
        fr_payload: dict[str, object],
        allow_verb_inflection: bool,
    ) -> list[CandidateSentence]:
        candidates: list[CandidateSentence] = []
        seen_sentences: set[str] = set()

        for candidate in self._fetch_tatoeba_sentences(canonical_french, allow_verb_inflection):
            sentence_key = candidate.sentence_fr.casefold()
            if sentence_key not in seen_sentences:
                seen_sentences.add(sentence_key)
                candidates.append(candidate)

        for candidate in self._extract_google_examples(
            canonical_french,
            fr_payload,
            allow_verb_inflection,
        ):
            sentence_key = candidate.sentence_fr.casefold()
            if sentence_key not in seen_sentences:
                seen_sentences.add(sentence_key)
                candidates.append(candidate)

        candidates.sort(key=self._sentence_simplicity_rank)
        return candidates

    def _sentence_simplicity_rank(self, candidate: CandidateSentence) -> tuple[int, int]:
        ends_with_period = 0 if candidate.sentence_fr.endswith(".") else 1
        return (ends_with_period, len(candidate.sentence_fr.split()))

    def _is_clean_natural_sentence(self, text_fr: str) -> bool:
        word_count = len(text_fr.split())
        if word_count < MIN_SENTENCE_WORDS or word_count > MAX_SENTENCE_WORDS:
            return False
        lower_text = text_fr.casefold()
        return not any(marker in lower_text for marker in DICTIONARY_ABBREVIATIONS)

    def _fetch_tatoeba_sentences(
        self,
        canonical_french: str,
        allow_verb_inflection: bool,
    ) -> list[CandidateSentence]:
        params = {
            "from": "fra",
            "to": "por",
            "query": f'"{canonical_french}"' if " " in canonical_french else canonical_french,
            "sort": "words",
        }
        headers = {"User-Agent": DEFAULT_USER_AGENT}
        try:
            response = self._http_session.get(
                TATOEBA_SEARCH_ENDPOINT,
                params=params,
                headers=headers,
                timeout=self._timeout_seconds,
            )
            if response.status_code != 200:
                return []
            payload = response.json()
        except (requests.RequestException, ValueError):
            return []

        results = payload.get("results", []) if isinstance(payload, dict) else []
        if not isinstance(results, list):
            return []

        extracted: list[CandidateSentence] = []
        for entry in results[:30]:
            if not isinstance(entry, dict):
                continue
            text_fr = str(entry.get("text", "")).strip()
            if not self._is_clean_natural_sentence(text_fr):
                continue
            matched_segment = self._find_segment_in_sentence(
                text_fr,
                canonical_french,
                allow_verb_inflection,
            )
            if not matched_segment:
                continue
            translation_pt = self._extract_tatoeba_pt_translation(entry)
            extracted.append(
                CandidateSentence(
                    sentence_fr=text_fr,
                    highlighted_segment=matched_segment,
                    translation_pt=translation_pt,
                )
            )
        return extracted

    def _extract_tatoeba_pt_translation(self, tatoeba_entry: dict[str, object]) -> str:
        translations = tatoeba_entry.get("translations", [])
        if not isinstance(translations, list):
            return ""
        for group in translations:
            if isinstance(group, list):
                for item in group:
                    if isinstance(item, dict) and item.get("text"):
                        return str(item["text"]).strip()
            if isinstance(group, dict) and group.get("text"):
                return str(group["text"]).strip()
        return ""

    def _extract_google_examples(
        self,
        canonical_french: str,
        fr_payload: dict[str, object],
        allow_verb_inflection: bool,
    ) -> list[CandidateSentence]:
        examples_wrapper = fr_payload.get("examples")
        if not isinstance(examples_wrapper, dict):
            return []
        raw_examples = examples_wrapper.get("example", [])
        if not isinstance(raw_examples, list):
            return []

        extracted: list[CandidateSentence] = []
        for item in raw_examples:
            if not isinstance(item, dict):
                continue
            raw_html = html.unescape(str(item.get("text", "")).strip())
            clean_sentence = re.sub(r"<[^>]+>", "", raw_html).strip()
            if clean_sentence and clean_sentence[-1] not in ".!?":
                clean_sentence = f"{clean_sentence}."
            if not self._is_clean_natural_sentence(clean_sentence):
                continue
            segment = self._find_segment_in_sentence(
                clean_sentence,
                canonical_french,
                allow_verb_inflection,
            )
            if not segment:
                continue
            extracted.append(
                CandidateSentence(
                    sentence_fr=clean_sentence,
                    highlighted_segment=segment,
                    translation_pt="",
                )
            )
        return extracted

    def _find_segment_in_sentence(
        self,
        sentence_fr: str,
        canonical_french: str,
        allow_verb_inflection: bool,
    ) -> str:
        escaped = re.escape(canonical_french)
        plural_pattern = rf"(?<!\w){escaped}(?:e?s|x)?(?!\w)"
        exact_or_plural = re.search(plural_pattern, sentence_fr, flags=re.IGNORECASE)
        if exact_or_plural:
            return exact_or_plural.group(0)

        if not allow_verb_inflection or len(canonical_french) < 4:
            return ""

        stem = canonical_french[:-2]
        inflected_match = re.search(
            rf"\b{re.escape(stem)}[A-Za-zÀ-ÖØ-öø-ÿŒœ]{{0,5}}\b",
            sentence_fr,
            flags=re.IGNORECASE,
        )
        if inflected_match:
            return inflected_match.group(0)
        return ""

    def _pair_senses_with_sentences(
        self,
        canonical_french: str,
        senses: list[SenseCluster],
        candidates: list[CandidateSentence],
    ) -> list[dict[str, object]]:
        used_sentences: set[str] = set()
        require_semantic_match = len(senses) > 1
        enriched_candidates = (
            self._ensure_candidate_translations(candidates[:10])
            if require_semantic_match
            else candidates
        )
        examples_output: list[dict[str, object]] = []

        for sense in senses[:MAX_EXAMPLES_PER_CARD]:
            chosen = self._pick_best_sentence_for_sense(
                sense,
                enriched_candidates,
                used_sentences,
            )
            if chosen is None and not require_semantic_match:
                available = [
                    c for c in enriched_candidates if c.sentence_fr.casefold() not in used_sentences
                ]
                chosen = available[0] if available else None
            if chosen is None:
                chosen = self._build_fallback_candidate(canonical_french, sense)
            used_sentences.add(chosen.sentence_fr.casefold())
            breakdowns = self._build_sentence_breakdowns(chosen, sense)
            examples_output.append(
                {
                    "sentence_fr": chosen.sentence_fr,
                    "highlighted_segment": chosen.highlighted_segment,
                    "word_breakdowns": breakdowns,
                }
            )
        return examples_output

    def _ensure_candidate_translations(
        self,
        candidates: list[CandidateSentence],
    ) -> list[CandidateSentence]:
        hydrated: list[CandidateSentence] = []
        for candidate in candidates:
            if candidate.translation_pt:
                hydrated.append(candidate)
                continue
            translated_payload = self._query_google_translate("fr", "pt", candidate.sentence_fr)
            translated_pt = self._extract_primary_translation(translated_payload)
            hydrated.append(
                CandidateSentence(
                    sentence_fr=candidate.sentence_fr,
                    highlighted_segment=candidate.highlighted_segment,
                    translation_pt=translated_pt,
                )
            )
        return hydrated

    def _pick_best_sentence_for_sense(
        self,
        sense: SenseCluster,
        candidates: list[CandidateSentence],
        used_sentences: set[str],
    ) -> CandidateSentence | None:
        available = [c for c in candidates if c.sentence_fr.casefold() not in used_sentences]
        if not available:
            return None

        meaning_roots = [
            m.strip().casefold()[:3]
            for m in sense.meanings_pt
            if len(m.strip()) >= 3
        ]
        for candidate in available:
            translation_lower = candidate.translation_pt.casefold()
            if translation_lower and any(root in translation_lower for root in meaning_roots):
                return candidate
        return None

    def _build_fallback_candidate(
        self,
        canonical_french: str,
        sense: SenseCluster,
    ) -> CandidateSentence:
        pos = sense.pos_pt
        term = canonical_french.strip()
        meanings_joined = " ".join(sense.meanings_pt).casefold()

        if "voar" in meanings_joined:
            sentence = f"Les oiseaux peuvent {term} dans le ciel."
        elif "roubar" in meanings_joined or "furtar" in meanings_joined:
            sentence = f"Il ne faut jamais {term} au magasin."
        elif pos.startswith("verbo") and " " in term:
            sentence = f"Nous devons {term} un nouveau projet."
        elif pos.startswith("verbo"):
            sentence = f"Il veut {term} avec ses amis."
        elif pos.startswith("adjetivo"):
            sentence = f"Ce projet est très {term}."
        elif pos.startswith("advérbio"):
            sentence = f"Il parle {term} aujourd’hui."
        elif pos.startswith("substantivo"):
            article = "L’" if term[:1].casefold() in "aeiouéèêëàâîïôùûh" else "Le "
            sentence = f"{article}{term} est très important."
        else:
            sentence = f"Nous utilisons cette expression comme {term} ici."
        return CandidateSentence(
            sentence_fr=sentence,
            highlighted_segment=term,
            translation_pt="",
        )

    def _build_sentence_breakdowns(
        self,
        candidate: CandidateSentence,
        sense: SenseCluster,
    ) -> list[dict[str, str]]:
        tokens = tokenize_french_sentence(candidate.sentence_fr, candidate.highlighted_segment)
        target_lower = candidate.highlighted_segment.strip().casefold()
        sense_meaning = "; ".join(sense.meanings_pt)
        breakdowns: list[dict[str, str]] = []

        for token in tokens:
            token_lower = token.casefold()
            if token_lower == target_lower:
                breakdowns.append(
                    {
                        "word": token,
                        "grammatical_class": sense.pos_pt,
                        "meaning_pt": sense_meaning,
                    }
                )
                continue

            functional = FUNCTIONAL_LEXICON.get(token_lower)
            if functional is not None:
                breakdowns.append(
                    {
                        "word": token,
                        "grammatical_class": functional.grammatical_class,
                        "meaning_pt": functional.meaning_pt,
                    }
                )
                continue

            grammatical_class, meaning_pt = self._lookup_word_details(token)
            breakdowns.append(
                {
                    "word": token,
                    "grammatical_class": grammatical_class,
                    "meaning_pt": meaning_pt,
                }
            )
        return breakdowns

    def _lookup_word_details(self, token_fr: str) -> tuple[str, str]:
        cache_key = token_fr.casefold()
        if cache_key in self._word_cache:
            return self._word_cache[cache_key]

        payload = self._query_google_translate("fr", "pt", token_fr)
        pos_label = self._extract_detailed_pos(token_fr, payload)
        meaning_pt = self._normalize_punctuation_spacing(
            self._extract_top_meanings(payload).lower()
        )
        result = (pos_label, meaning_pt)
        self._word_cache[cache_key] = result
        return result

    def _extract_detailed_pos(self, token_fr: str, payload: dict[str, object]) -> str:
        raw_dict = payload.get("dict")
        if isinstance(raw_dict, list) and raw_dict and isinstance(raw_dict[0], dict):
            raw_pos = str(raw_dict[0].get("pos", "")).strip().casefold()
            base_pos = POS_TRANSLATIONS_PT.get(raw_pos, raw_pos)
            if base_pos:
                return self._enrich_pos_with_base_form(base_pos, token_fr, payload)

        definitions = payload.get("definitions")
        if isinstance(definitions, list):
            for group in definitions:
                if not isinstance(group, dict):
                    continue
                raw_pos = str(group.get("pos", "")).strip().casefold()
                base_pos = POS_TRANSLATIONS_PT.get(raw_pos, raw_pos)
                if base_pos:
                    return self._enrich_pos_with_base_form(base_pos, token_fr, payload)

        en_payload = self._query_google_translate("fr", "en", token_fr)
        en_dict = en_payload.get("dict")
        if isinstance(en_dict, list) and en_dict and isinstance(en_dict[0], dict):
            raw_pos = str(en_dict[0].get("pos", "")).strip().casefold()
            base_pos = POS_TRANSLATIONS_PT.get(raw_pos, raw_pos)
            if base_pos:
                return self._enrich_pos_with_base_form(base_pos, token_fr, payload)

        if " " in token_fr.strip():
            return "expressão"
        return "substantivo"

    def _enrich_pos_with_base_form(
        self,
        base_pos: str,
        token_fr: str,
        payload: dict[str, object],
    ) -> str:
        base_form = self._extract_base_form(payload)
        if base_pos == "verbo" and base_form:
            return f"verbo — infinitivo: {base_form}"
        if (
            base_pos == "substantivo"
            and base_form
            and token_fr.casefold() != base_form.casefold()
            and token_fr.casefold().endswith(("s", "x"))
        ):
            return "substantivo plural"
        return base_pos

    def _extract_base_form(self, payload: dict[str, object]) -> str:
        definitions = payload.get("definitions")
        if not isinstance(definitions, list):
            return ""
        for group in definitions:
            if isinstance(group, dict) and group.get("base_form"):
                return str(group["base_form"]).strip().casefold()
        return ""

    def _extract_top_meanings(self, payload: dict[str, object]) -> str:
        raw_dict = payload.get("dict")
        if isinstance(raw_dict, list) and raw_dict and isinstance(raw_dict[0], dict):
            terms = raw_dict[0].get("terms", [])
            if isinstance(terms, list) and terms:
                selected = [
                    self._normalize_punctuation_spacing(str(term).strip())
                    for term in terms[:MAX_MEANINGS_PER_WORD]
                    if str(term).strip()
                ]
                if selected:
                    return "; ".join(selected)

        alternatives = payload.get("alternative_translations")
        if isinstance(alternatives, list) and alternatives and isinstance(alternatives[0], dict):
            alt_items = alternatives[0].get("alternative", [])
            if isinstance(alt_items, list):
                collected: list[str] = []
                for item in alt_items:
                    if not isinstance(item, dict):
                        continue
                    candidate = self._normalize_punctuation_spacing(
                        str(item.get("word_postproc", "")).strip()
                    )
                    if (
                        candidate
                        and candidate.casefold() not in {c.casefold() for c in collected}
                        and len(collected) < MAX_MEANINGS_PER_WORD
                    ):
                        collected.append(candidate)
                if collected:
                    return "; ".join(collected)

        primary = self._normalize_punctuation_spacing(self._extract_primary_translation(payload))
        return primary or "-"

    def _normalize_punctuation_spacing(self, text: str) -> str:
        return re.sub(r"\s+([!?,.;:])", r"\1", text).strip()

    def _extract_primary_translation(self, payload: dict[str, object]) -> str:
        sentences = payload.get("sentences", [])
        if not isinstance(sentences, list):
            return ""
        chunks = [
            str(item.get("trans", "")).strip()
            for item in sentences
            if isinstance(item, dict) and item.get("trans")
        ]
        return " ".join(chunks).strip()

    def _query_google_translate(
        self,
        source_lang: str,
        target_lang: str,
        query_text: str,
    ) -> dict[str, object]:
        params: list[tuple[str, str]] = [
            ("client", "gtx"),
            ("sl", source_lang),
            ("tl", target_lang),
            ("hl", "pt-BR"),
            ("dj", "1"),
            ("dt", "t"),
            ("dt", "bd"),
            ("dt", "md"),
            ("dt", "ex"),
            ("dt", "at"),
            ("q", query_text),
        ]
        headers = {"User-Agent": DEFAULT_USER_AGENT}
        try:
            response = self._http_session.get(
                GOOGLE_TRANSLATE_ENDPOINT,
                params=params,
                headers=headers,
                timeout=self._timeout_seconds,
            )
        except requests.RequestException as error:
            raise LexicalProviderError(
                f"Falha de conexão com o Google Translate para '{query_text}': {error}"
            ) from error

        if response.status_code != 200:
            raise LexicalProviderError(
                f"Google Translate retornou status {response.status_code} para '{query_text}'."
            )
        try:
            parsed = response.json()
        except ValueError as error:
            raise LexicalProviderError(
                f"Resposta inválida do Google Translate para '{query_text}'."
            ) from error

        if not isinstance(parsed, dict):
            raise LexicalProviderError(
                f"Formato inesperado do Google Translate para '{query_text}'."
            )
        return parsed
