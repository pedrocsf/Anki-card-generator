import hashlib
from pathlib import Path

import requests

from anki_french_cards.domain.entities.audio_clip import AudioClip
from anki_french_cards.domain.exceptions.card_generation_error import AudioSynthesisError
from anki_french_cards.domain.repositories.audio_synthesizer_repository import (
    AudioSynthesizerRepository,
)

GOOGLE_TTS_ENDPOINT = "https://translate.google.com/translate_tts"
FRENCH_LANGUAGE_CODE = "fr"
TTS_CLIENT_NAME = "tw-ob"
DEFAULT_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
DEFAULT_TIMEOUT_SECONDS = 15.0


class GoogleTtsAudioRepository(AudioSynthesizerRepository):
    def __init__(
        self,
        media_directory: Path,
        http_session: requests.Session | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._media_directory = media_directory
        self._http_session = http_session or requests.Session()
        self._timeout_seconds = timeout_seconds

    def synthesize_french(self, text_fr: str) -> AudioClip:
        cleaned_text = text_fr.strip()
        if not cleaned_text:
            raise AudioSynthesisError("Texto em francês vazio para síntese de áudio.")

        self._media_directory.mkdir(parents=True, exist_ok=True)
        filename = self._build_google_filename(cleaned_text)
        target_path = self._media_directory / filename

        if target_path.exists() and target_path.stat().st_size > 0:
            return AudioClip(
                spoken_text=cleaned_text,
                filename=filename,
                file_path=target_path,
            )

        audio_bytes = self._download_mp3(cleaned_text)
        target_path.write_bytes(audio_bytes)
        return AudioClip(
            spoken_text=cleaned_text,
            filename=filename,
            file_path=target_path,
        )

    def _build_google_filename(self, text_fr: str) -> str:
        digest = hashlib.sha256(text_fr.casefold().encode("utf-8")).hexdigest()
        blocks = (
            digest[0:8],
            digest[8:16],
            digest[16:24],
            digest[24:32],
            digest[32:40],
        )
        return f"google-{'-'.join(blocks)}.mp3"

    def _download_mp3(self, text_fr: str) -> bytes:
        params = {
            "ie": "UTF-8",
            "client": TTS_CLIENT_NAME,
            "tl": FRENCH_LANGUAGE_CODE,
            "q": text_fr,
        }
        headers = {"User-Agent": DEFAULT_USER_AGENT}
        try:
            response = self._http_session.get(
                GOOGLE_TTS_ENDPOINT,
                params=params,
                headers=headers,
                timeout=self._timeout_seconds,
            )
        except requests.RequestException as error:
            raise AudioSynthesisError(
                f"Erro de rede ao sintetizar áudio para '{text_fr}': {error}"
            ) from error

        if response.status_code != 200 or not response.content:
            raise AudioSynthesisError(
                f"Google TTS retornou status {response.status_code} para '{text_fr}'."
            )
        return response.content
