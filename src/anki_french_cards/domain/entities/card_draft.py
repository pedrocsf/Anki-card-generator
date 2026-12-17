from dataclasses import dataclass

from anki_french_cards.domain.entities.audio_clip import AudioClip

FRENCH_DECK_ID = 1755045108683
FRENCH_DECK_NAME = "Français"
BASIC_NOTETYPE_ID = 1550370553176
BASIC_NOTETYPE_NAME = "Basic"
MAX_EXAMPLES_PER_CARD = 3
HIGHLIGHT_COLOR_RGB = "rgb(0, 0, 255)"


@dataclass(frozen=True)
class CardDraft:
    source_term: str
    canonical_french: str
    front_html: str
    back_html: str
    audio_clips: tuple[AudioClip, ...]
