from pathlib import Path

from anki_french_cards.domain.entities.generation_request import PackageExportRequest
from anki_french_cards.domain.exceptions.card_generation_error import PackageExportError
from anki_french_cards.domain.repositories.apkg_exporter_repository import (
    ApkgExporterRepository,
)


class ExportAnkiPackage:
    def __init__(self, apkg_exporter: ApkgExporterRepository) -> None:
        self._apkg_exporter = apkg_exporter

    def execute(self, request: PackageExportRequest) -> Path:
        if not request.cards:
            raise PackageExportError("Não há cartões gerados para exportar no pacote .apkg.")
        return self._apkg_exporter.export_package(request)
