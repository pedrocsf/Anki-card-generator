<div align="center">

# anki-fr

### A CLI generator for contextualized French Anki flashcards with pronunciation audio.

**Turn raw notes in Portuguese or French into ready-to-study cards via `.apkg` or AnkiConnect.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Anki](https://img.shields.io/badge/Anki-.apkg_%7C_AnkiConnect-0284c7?style=flat-square)](#quick-start)
[![Audio](https://img.shields.io/badge/TTS-French_MP3-0f172a?style=flat-square)](#card-format)
[![Providers](https://img.shields.io/badge/Lexical-Google_%7C_Gemini_%7C_Claude_%7C_JSON-1d4ed8?style=flat-square)](#features)
[![Architecture](https://img.shields.io/badge/Architecture-Clean_+_MVC-334155?style=flat-square)](#architecture)

[Features](#features) · [Quick start](#quick-start) · [Card format](#card-format) · [Architecture](#architecture) · [Repository layout](#repository-layout)

</div>

<br />

`anki-fr` takes vocabulary notes written in **Brazilian Portuguese** or **French**, builds 1 to 3 simple contextualized French sentences ordered by usage frequency, synthesizes French `.mp3` audio for the highlighted target expression, and produces a word-by-word grammatical breakdown in Portuguese on the back. Cards merge directly into an existing Anki deck (default: `Français`) either as an `.apkg` package or live over **AnkiConnect**.

## Features

- **Bilingual input.** Accepts single words or idioms annotated in PT-BR or French, from CLI arguments or `.txt` files.
- **Frequency-ordered examples.** Generates 1 example per distinct sense (up to 3), ordered from most common to least common, or skips example sentences for standalone idioms like `Comme ça !`.
- **Word-by-word back card.** Breaks down every token in exact appearance order (including repeated words) as `<strong>Word</strong> (<em>grammatical class</em>): meaning`.
- **Embedded French audio.** Downloads `fr` MP3 pronunciation for each distinct highlighted target and attaches `[sound:google-*.mp3]`.
- **Pluggable providers.** Uses Google Translate + Tatoeba out of the box (no API key required), with optional Gemini, Claude, or prebuilt `--from-json` input.
- **Direct Anki delivery.** Pushes notes and media straight to a running Anki instance via AnkiConnect (`2055492159`), with automatic `.apkg` fallback when Anki is closed.

## Quick start

```sh
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Export an `.apkg` package from inline terms or a `.txt` list:

```sh
.venv/bin/anki-fr "custo" "voler" "Comme ça !" -o francais.apkg
.venv/bin/anki-fr words.txt -o francais.apkg
```

Push directly into a running Anki deck via AnkiConnect (requires add-on `2055492159`):

```sh
.venv/bin/anki-fr words.txt --anki-connect --deck "Français"
```

Import structured entries from JSON (`--print-json-schema` prints a sample payload) or select an API backup provider (`gemini` / `claude`, configured via `.env`):

```sh
.venv/bin/anki-fr --from-json cards.json --anki-connect --deck "Français"
.venv/bin/anki-fr words.txt -p gemini -o francais.apkg
```

## Card format

| Side | Rendered output |
|---|---|
| **Front** | `Le <span style="color: rgb(0, 0, 255);"><strong>coût</strong></span> du voyage est très élevé. [sound:google-....mp3]` |
| **Back** | `<strong>Le</strong> (<em>artigo definido masculino</em>): o`<br>`<strong>Coût</strong> (<em>substantivo masculino</em>): custo; preço`<br>`<strong>Du</strong> (<em>artigo contraído masculino</em>): do`<br>`<strong>Voyage</strong> (<em>substantivo masculino</em>): viagem`<br>`<strong>Est</strong> (<em>verbo irregular — infinitivo: être</em>): é; está`<br>`<strong>Très</strong> (<em>advérbio</em>): muito`<br>`<strong>Élevé</strong> (<em>adjetivo — feminino: élevée</em>): alto; elevado` |

## Architecture

```
┌─────────────────────────── presentation (MVC) ────────────────────────────┐
│  cli.py → CardGenerationController → TerminalCardGenerationView           │
└────────────────────────────────────┬──────────────────────────────────────┘
                                     │
┌────────────────────────────────────▼──────────────────────────────────────┐
│                                  domain                                   │
│  Entities  : CardDraft, LexicalAnalysis, ExampleSentence, WordBreakdown   │
│  Use cases : LoadInputTerms, GenerateCardFromTerm,                        │
│              ExportAnkiPackage, PushCardsToAnkiConnect                    │
└────────────────────────────────────▲──────────────────────────────────────┘
                                     │
┌────────────────────────────────────┴──────────────────────────────────────┐
│                                   data                                    │
│  Lexical   : GoogleTranslate, Gemini, Claude, Fallback, PrebuiltJson      │
│  Delivery  : GoogleTtsAudio, GenankiApkgExporter, HttpAnkiConnect         │
└───────────────────────────────────────────────────────────────────────────┘
```

## Repository layout

```
src/anki_french_cards/
  cli.py                CLI parser, .env loader and dependency wiring
  domain/               entities, exceptions, repository interfaces and use cases
  data/                 Google/Gemini/Claude/JSON providers, Google TTS, .apkg and AnkiConnect
  presentation/         MVC controller and terminal view
tests/                  unit and integration tests for domain, data and presentation
pyproject.toml          package metadata and `anki-fr` console script
.env.example            optional API key variables for Gemini and Claude
```
