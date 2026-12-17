import json
import sqlite3
import zipfile
from pathlib import Path

from anki_french_cards.data.lexical_providers.fallback_lexical_provider import (
    FallbackLexicalProvider,
)
from anki_french_cards.data.lexical_providers.french_grammar_catalog import (
    is_context_free_expression,
    tokenize_french_sentence,
)
from anki_french_cards.data.lexical_providers.google_translate_lexical_provider import (
    GoogleTranslateLexicalProvider,
)
from anki_french_cards.data.repositories.genanki_apkg_exporter_repository import (
    GenankiApkgExporterRepository,
)
from anki_french_cards.data.repositories.http_anki_connect_repository import (
    AnkiConnectConfig,
    HttpAnkiConnectRepository,
)
from anki_french_cards.domain.entities.audio_clip import AudioClip
from anki_french_cards.domain.entities.card_draft import (
    BASIC_NOTETYPE_ID,
    FRENCH_DECK_ID,
    FRENCH_DECK_NAME,
    CardDraft,
)
from anki_french_cards.domain.entities.generation_request import (
    AnkiConnectPushRequest,
    PackageExportRequest,
)
from anki_french_cards.domain.entities.lexical_analysis import LexicalAnalysis
from anki_french_cards.domain.entities.word_breakdown import WordBreakdown
from anki_french_cards.domain.exceptions.card_generation_error import (
    LexicalProviderError,
)
from anki_french_cards.domain.repositories.lexical_generator_repository import (
    LexicalGeneratorRepository,
)


class FakeHttpResponse:
    def __init__(self, payload: object, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = json.dumps(payload)

    def json(self) -> object:
        return self._payload


class FakeGoogleHttpSession:
    def get(self, url: str, **kwargs: object) -> FakeHttpResponse:
        if "tatoeba.org" in url:
            return FakeHttpResponse(
                {
                    "results": [
                        {
                            "text": "L'oiseau vole dans le ciel.",
                            "translations": [[{"text": "O pássaro voa no céu."}]],
                        },
                        {
                            "text": "Il vole de l'argent au marché.",
                            "translations": [[{"text": "Ele rouba dinheiro no mercado."}]],
                        },
                    ]
                }
            )

        params = dict(kwargs.get("params", []))
        sl = params.get("sl")
        tl = params.get("tl")
        query = str(params.get("q", "")).casefold()

        if sl == "fr" and tl == "pt" and query == "voar":
            return FakeHttpResponse({"src": "fr", "sentences": [{"trans": "voar"}]})
        if sl == "pt" and tl == "fr" and query == "voar":
            return FakeHttpResponse(
                {
                    "src": "pt",
                    "sentences": [{"trans": "voler"}],
                    "definitions": [{"pos": "verbo", "base_form": "voar"}],
                }
            )
        if sl == "fr" and tl == "pt" and query == "voler":
            return FakeHttpResponse(
                {
                    "src": "fr",
                    "sentences": [{"trans": "voar"}],
                    "dict": [
                        {
                            "pos": "verb",
                            "terms": ["voar", "roubar"],
                            "entry": [
                                {
                                    "word": "voar",
                                    "reverse_translation": ["voler", "planer"],
                                    "score": 0.35,
                                },
                                {
                                    "word": "roubar",
                                    "reverse_translation": ["voler", "dérober"],
                                    "score": 0.21,
                                },
                            ],
                        }
                    ],
                }
            )
        return FakeHttpResponse(
            {
                "src": "fr",
                "sentences": [{"trans": f"trad_{query}"}],
                "dict": [{"pos": "noun", "terms": [f"sig_{query}"]}],
            }
        )


class FailingProvider(LexicalGeneratorRepository):
    def analyze_term(self, raw_term: str) -> LexicalAnalysis:
        raise LexicalProviderError("falha simulada")


class SucceedingBackupProvider(LexicalGeneratorRepository):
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


def test_tokenizer_preserves_multiword_highlight_and_elisions() -> None:
    tokens = tokenize_french_sentence(
        "J’imagine que le système est mis en place dans le bureau.",
        "mis en place",
    )
    assert tokens == [
        "J’",
        "imagine",
        "que",
        "le",
        "système",
        "est",
        "mis en place",
        "dans",
        "le",
        "bureau",
    ]


def test_context_free_detection_matches_specific_idioms() -> None:
    assert is_context_free_expression("Comme ça !") is True
    assert is_context_free_expression("Laisse tomber") is True
    assert is_context_free_expression("coût") is False


def test_google_provider_orders_multiple_senses_by_frequency() -> None:
    provider = GoogleTranslateLexicalProvider(http_session=FakeGoogleHttpSession())

    analysis = provider.analyze_term("voar")

    assert analysis.canonical_french == "voler"
    assert analysis.is_context_free is False
    assert len(analysis.examples) == 2
    assert analysis.examples[0].sentence_fr == "L'oiseau vole dans le ciel."
    assert analysis.examples[1].sentence_fr == "Il vole de l'argent au marché."


def test_fallback_provider_uses_backup_on_primary_error() -> None:
    fallback = FallbackLexicalProvider((FailingProvider(), SucceedingBackupProvider()))

    result = fallback.analyze_term("Comme ça !")

    assert result.canonical_french == "Comme ça !"
    assert result.is_context_free is True


def test_genanki_exporter_embeds_exact_deck_id_notetype_id_and_mp3(
    tmp_path: Path,
) -> None:
    mp3_path = tmp_path / "google-11111111-22222222-33333333-44444444-55555555.mp3"
    mp3_path.write_bytes(b"ID3-real-audio-content")
    clip = AudioClip(
        spoken_text="coût",
        filename=mp3_path.name,
        file_path=mp3_path,
    )
    card = CardDraft(
        source_term="custo",
        canonical_french="coût",
        front_html=f'Le <span style="color: rgb(0, 0, 255);"><strong>coût</strong></span> est bas. [sound:{mp3_path.name}]',
        back_html="<strong>Le</strong> (<em>artigo definido masculino</em>): o",
        audio_clips=(clip,),
    )
    output_apkg = tmp_path / "francais.apkg"
    exporter = GenankiApkgExporterRepository()

    exported = exporter.export_package(
        PackageExportRequest(cards=(card,), output_path=output_apkg)
    )

    assert exported.is_file()
    extract_dir = tmp_path / "unzipped"
    with zipfile.ZipFile(exported, "r") as archive:
        archive.extractall(extract_dir)

    media_map = json.loads((extract_dir / "media").read_text(encoding="utf-8"))
    assert mp3_path.name in media_map.values()

    conn = sqlite3.connect(extract_dir / "collection.anki2")
    decks_raw, models_raw = conn.execute("SELECT decks, models FROM col").fetchone()
    decks = json.loads(decks_raw)
    models = json.loads(models_raw)

    assert str(FRENCH_DECK_ID) in decks
    assert decks[str(FRENCH_DECK_ID)]["name"] == FRENCH_DECK_NAME
    assert str(BASIC_NOTETYPE_ID) in models
    note_flds = conn.execute("SELECT flds FROM notes").fetchone()[0]
    assert "rgb(0, 0, 255)" in note_flds
    conn.close()


class FakeAnkiConnectSession:
    def __init__(self) -> None:
        self.actions: list[tuple[str, dict[str, object]]] = []

    def post(self, url: str, **kwargs: object) -> FakeHttpResponse:
        body = kwargs.get("json", {})
        assert isinstance(body, dict)
        action = str(body.get("action"))
        params = body.get("params", {})
        assert isinstance(params, dict)
        self.actions.append((action, params))

        if action == "version":
            return FakeHttpResponse({"result": 6, "error": None})
        if action == "createDeck":
            return FakeHttpResponse({"result": 12345, "error": None})
        if action == "modelNames":
            return FakeHttpResponse({"result": ["Basic"], "error": None})
        if action == "modelFieldNames":
            return FakeHttpResponse({"result": ["Front", "Back"], "error": None})
        if action == "storeMediaFile":
            return FakeHttpResponse({"result": params.get("filename"), "error": None})
        if action == "canAddNotes":
            return FakeHttpResponse({"result": [True], "error": None})
        if action == "addNote":
            return FakeHttpResponse({"result": 99999, "error": None})
        return FakeHttpResponse({"result": None, "error": f"unexpected {action}"})


def test_http_anki_connect_repository_uploads_mp3_and_adds_note(tmp_path: Path) -> None:
    mp3_path = tmp_path / "google-audio.mp3"
    mp3_path.write_bytes(b"ID3-audio")
    clip = AudioClip(spoken_text="coût", filename=mp3_path.name, file_path=mp3_path)
    card = CardDraft(
        source_term="custo",
        canonical_french="coût",
        front_html="Le coût. [sound:google-audio.mp3]",
        back_html="<strong>Le</strong> (<em>artigo</em>): o",
        audio_clips=(clip,),
    )
    fake_session = FakeAnkiConnectSession()
    repo = HttpAnkiConnectRepository(AnkiConnectConfig(), http_session=fake_session)

    result = repo.push_cards(
        AnkiConnectPushRequest(cards=(card,), deck_name="Français")
    )

    assert result.added_count == 1
    assert result.skipped_duplicates_count == 0
    called_names = [name for name, _ in fake_session.actions]
    assert called_names == [
        "version",
        "createDeck",
        "modelNames",
        "modelFieldNames",
        "storeMediaFile",
        "canAddNotes",
        "addNote",
    ]

