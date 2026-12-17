from abc import ABC, abstractmethod

from anki_french_cards.domain.entities.audio_clip import AudioClip


class AudioSynthesizerRepository(ABC):
    @abstractmethod
    def synthesize_french(self, text_fr: str) -> AudioClip:
        raise NotImplementedError
