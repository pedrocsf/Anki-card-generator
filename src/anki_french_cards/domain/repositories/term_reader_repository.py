from abc import ABC, abstractmethod
from pathlib import Path


class TermReaderRepository(ABC):
    @abstractmethod
    def read_terms(self, file_path: Path) -> list[str]:
        raise NotImplementedError
