import json
import re

from anki_french_cards.data.models.lexical_entry_dto import LexicalEntryDto
from anki_french_cards.domain.exceptions.card_generation_error import LexicalProviderError

SYSTEM_INSTRUCTIONS = """Você gera cartões do baralho Anki 'Français' para um estudante brasileiro.
Receba um termo ou expressão anotado em português (PT-BR) ou em francês (FR) e retorne APENAS um JSON válido com esta estrutura exata:
{
  "canonical_french": "palavra ou expressão em francês",
  "is_context_free": false,
  "examples": [
    {
      "sentence_fr": "Frase contextualizada simples em francês.",
      "highlighted_segment": "trecho exato da palavra/expressão dentro de sentence_fr",
      "word_breakdowns": [
        {
          "word": "Palavra",
          "grammatical_class": "classe gramatical detalhada em português",
          "meaning_pt": "significado em português"
        }
      ]
    }
  ],
  "isolated_breakdowns": []
}

Regras obrigatórias:
1. Se o termo vier em PT-BR, traduza para a palavra ou expressão natural equivalente em francês em 'canonical_french'.
2. Se a expressão for muito específica/idiomática e não precisar de frase de contexto (ex.: 'Comme ça !', 'Ça marche', 'Laisse tomber'), defina 'is_context_free': true, deixe 'examples': [] e preencha 'isolated_breakdowns' com a tradução no formato word/grammatical_class/meaning_pt.
3. Caso contrário ('is_context_free': false), gere de 1 a no máximo 3 exemplos em 'examples':
   - Se a palavra/expressão tiver apenas 1 uso comum, gere apenas 1 exemplo simples.
   - Se tiver mais de 1 uso distinto relevante, gere 1 exemplo simples para cada uso, ordenados SEMPRE do uso mais frequente para o menos frequente, com limite máximo de 3 exemplos.
4. Em cada exemplo, 'word_breakdowns' deve listar TODAS as palavras (ou a expressão destacada agrupada) da frase 'sentence_fr' na EXATA ordem em que aparecem, MESMO QUE SE REPITAM.
5. 'grammatical_class' deve estar em português no estilo: 'artigo definido masculino', 'substantivo masculino', 'verbo irregular — infinitivo: être', 'adjetivo — feminino: élevée', 'advérbio', 'preposição'.
"""


def build_user_prompt(raw_term: str) -> str:
    return f"Gere a análise em JSON para o termo/expressão: {raw_term}"


def parse_llm_lexical_json(source_term: str, raw_text: str) -> LexicalEntryDto:
    cleaned = _strip_markdown_fences(raw_text)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as error:
        raise LexicalProviderError(
            f"Resposta JSON inválida do provedor de IA para '{source_term}': {error}"
        ) from error

    if not isinstance(parsed, dict):
        raise LexicalProviderError(f"Estrutura inesperada do provedor de IA para '{source_term}'.")

    canonical_french = str(parsed.get("canonical_french", "")).strip()
    is_context_free = bool(parsed.get("is_context_free", False))
    examples = parsed.get("examples", [])
    isolated = parsed.get("isolated_breakdowns", [])

    if not isinstance(examples, list) or not isinstance(isolated, list):
        raise LexicalProviderError(
            f"Campos 'examples' ou 'isolated_breakdowns' inválidos para '{source_term}'."
        )

    return LexicalEntryDto(
        source_term=source_term,
        canonical_french=canonical_french,
        is_context_free=is_context_free,
        examples=examples,
        isolated_breakdowns=isolated,
    )


def _strip_markdown_fences(raw_text: str) -> str:
    stripped = raw_text.strip()
    fenced_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", stripped, flags=re.DOTALL)
    if fenced_match:
        return fenced_match.group(1).strip()
    return stripped
