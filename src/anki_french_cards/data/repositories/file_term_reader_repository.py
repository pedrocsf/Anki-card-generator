from pathlib import Path

from anki_french_cards.domain.exceptions.card_generation_error import CardGenerationError
from anki_french_cards.domain.repositories.term_reader_repository import TermReaderRepository


class FileTermReaderRepository(TermReaderRepository):
    def read_terms(self, file_path: Path) -> list[str]:
        if not file_path.exists():
            raise CardGenerationError(f"Arquivo de entrada não encontrado: {file_path}")
        if not file_path.is_file():
            raise CardGenerationError(f"O caminho informado não é um arquivo: {file_path}")
        try:
            content = file_path.read_text(encoding="utf-8")
        except OSError as error:
            raise CardGenerationError(
                f"Falha ao ler o arquivo '{file_path}': {error}"
            ) from error
        return [line.strip() for line in content.splitlines() if line.strip()]
