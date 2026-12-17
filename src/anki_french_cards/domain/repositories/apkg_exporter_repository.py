from abc import ABC, abstractmethod
from pathlib import Path

from anki_french_cards.domain.entities.generation_request import PackageExportRequest


class ApkgExporterRepository(ABC):
    @abstractmethod
    def export_package(self, request: PackageExportRequest) -> Path:
        raise NotImplementedError
