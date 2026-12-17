from dataclasses import dataclass
from pathlib import Path

from anki_french_cards.domain.entities.card_draft import FRENCH_DECK_NAME, CardDraft


@dataclass(frozen=True)
class InputTermsSource:
    inline_terms: tuple[str, ...]
    file_path: Path | None = None


@dataclass(frozen=True)
class PackageExportRequest:
    cards: tuple[CardDraft, ...]
    output_path: Path
    deck_name: str = FRENCH_DECK_NAME


@dataclass(frozen=True)
class AnkiConnectPushRequest:
    cards: tuple[CardDraft, ...]
    deck_name: str = FRENCH_DECK_NAME


@dataclass(frozen=True)
class AnkiConnectPushResult:
    deck_name: str
    added_count: int
    skipped_duplicates_count: int
