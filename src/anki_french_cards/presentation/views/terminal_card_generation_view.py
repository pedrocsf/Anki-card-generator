import re
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from anki_french_cards.domain.entities.card_draft import CardDraft
from anki_french_cards.domain.entities.generation_request import AnkiConnectPushResult


@dataclass(frozen=True)
class CardProgressReport:
    current_index: int
    total_terms: int
    card: CardDraft


@dataclass(frozen=True)
class PackageExportReport:
    output_path: Path
    card_count: int
    deck_name: str


class CardGenerationView(ABC):
    @abstractmethod
    def show_start(self, total_terms: int, provider_label: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def show_card_generated(self, report: CardProgressReport) -> None:
        raise NotImplementedError

    @abstractmethod
    def show_term_error(self, term: str, error_message: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def show_anki_connect_pushed(self, result: AnkiConnectPushResult) -> None:
        raise NotImplementedError

    @abstractmethod
    def show_anki_connect_fallback(self, reason: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def show_package_exported(self, report: PackageExportReport) -> None:
        raise NotImplementedError

    @abstractmethod
    def show_fatal_error(self, error_message: str) -> None:
        raise NotImplementedError


class TerminalCardGenerationView(CardGenerationView):
    def __init__(
        self,
        show_preview: bool = True,
        stdout_stream: TextIO | None = None,
        stderr_stream: TextIO | None = None,
    ) -> None:
        self._show_preview = show_preview
        self._stdout = stdout_stream or sys.stdout
        self._stderr = stderr_stream or sys.stderr

    def show_start(self, total_terms: int, provider_label: str) -> None:
        self._stdout.write(
            f"Processando {total_terms} termo(s) com provedor '{provider_label}'...\n"
        )

    def show_card_generated(self, report: CardProgressReport) -> None:
        header = (
            f"[{report.current_index}/{report.total_terms}] "
            f"{report.card.source_term} -> {report.card.canonical_french} "
            f"({len(report.card.audio_clips)} áudio(s))\n"
        )
        self._stdout.write(header)
        if not self._show_preview:
            return
        front_preview = self._strip_html(report.card.front_html)
        back_preview = self._strip_html(report.card.back_html)
        self._stdout.write(f"  Frente:\n    {front_preview.replace(chr(10), chr(10) + '    ')}\n")
        self._stdout.write(f"  Verso:\n    {back_preview.replace(chr(10), chr(10) + '    ')}\n")

    def show_term_error(self, term: str, error_message: str) -> None:
        self._stderr.write(f"[ERRO] '{term}': {error_message}\n")

    def show_anki_connect_pushed(self, result: AnkiConnectPushResult) -> None:
        summary = (
            f"\nAnkiConnect -> baralho '{result.deck_name}': "
            f"{result.added_count} adicionada(s)"
        )
        if result.skipped_duplicates_count > 0:
            summary += f", {result.skipped_duplicates_count} duplicada(s) ignorada(s)"
        self._stdout.write(f"{summary}.\n")

    def show_anki_connect_fallback(self, reason: str) -> None:
        self._stderr.write(
            f"[AVISO] {reason}\nSalvando pacote .apkg local como fallback...\n"
        )

    def show_package_exported(self, report: PackageExportReport) -> None:
        self._stdout.write(
            f"\nPacote exportado com {report.card_count} cartão(ões) "
            f"para o baralho '{report.deck_name}': {report.output_path}\n"
        )

    def show_fatal_error(self, error_message: str) -> None:
        self._stderr.write(f"Falha na geração: {error_message}\n")

    def _strip_html(self, html_content: str) -> str:
        with_breaks = re.sub(r"<br\s*/?>\s*\n?", "\n", html_content, flags=re.IGNORECASE)
        return re.sub(r"<[^>]+>", "", with_breaks).strip()
