import re
from dataclasses import dataclass


@dataclass(frozen=True)
class FunctionalEntry:
    grammatical_class: str
    meaning_pt: str


CONTEXT_FREE_EXPRESSIONS: frozenset[str] = frozenset(
    {
        "comme ça",
        "comme ça !",
        "ça marche",
        "ça marche !",
        "laisse tomber",
        "laissez tomber",
        "c'est n'importe quoi",
        "c’est n’importe quoi",
        "n'importe quoi",
        "n’importe quoi",
        "tant pis",
        "tant mieux",
        "pas du tout",
        "bien sûr",
        "tout à fait",
        "peu importe",
        "ça y est",
        "ça y est !",
        "allons-y",
        "allons-y !",
        "vas-y",
        "vas-y !",
        "de rien",
        "je t'en prie",
        "je vous en prie",
        "à bientôt",
        "à tout à l'heure",
        "à tout à l’heure",
        "bon courage",
        "bonne chance",
        "s'il vous plaît",
        "s’il vous plaît",
        "s'il te plaît",
        "s’il te plaît",
        "voilà",
        "voilà !",
        "ça va",
        "ça va ?",
        "bof",
        "zut",
        "zut !",
        "mince !",
        "carrément",
        "carrément !",
        "du coup",
        "en fait",
        "bref",
    }
)

MULTIWORD_UNITS: tuple[str, ...] = (
    "n’a pas",
    "n'a pas",
    "ne sont pas",
    "n’est pas",
    "n'est pas",
    "il y a",
    "auprès de",
    "près de",
    "avant de",
    "à côté de",
    "en train de",
    "de la",
    "tout le monde",
    "aujourd’hui",
    "aujourd'hui",
    "quelqu’un",
    "quelqu'un",
    "peut-être",
    "c’est-à-dire",
    "c'est-à-dire",
    "s’il vous plaît",
    "s'il vous plaît",
    "s’il te plaît",
    "s'il te plaît",
)

ELIDED_PREFIXES: tuple[str, ...] = (
    "qu’",
    "qu'",
    "j’",
    "j'",
    "c’",
    "c'",
    "l’",
    "l'",
    "d’",
    "d'",
    "n’",
    "n'",
    "s’",
    "s'",
    "m’",
    "m'",
    "t’",
    "t'",
)

POS_TRANSLATIONS_PT: dict[str, str] = {
    "noun": "substantivo",
    "substantivo": "substantivo",
    "verb": "verbo",
    "verbo": "verbo",
    "adjective": "adjetivo",
    "adjetivo": "adjetivo",
    "adverb": "advérbio",
    "advérbio": "advérbio",
    "preposition": "preposição",
    "preposição": "preposição",
    "pronoun": "pronome",
    "pronome": "pronome",
    "conjunction": "conjunção",
    "conjunção": "conjunção",
    "interjection": "interjeição",
    "interjeição": "interjeição",
    "article": "artigo",
    "artigo": "artigo",
    "phrase": "expressão",
    "expressão": "expressão",
}

FUNCTIONAL_LEXICON: dict[str, FunctionalEntry] = {
    "le": FunctionalEntry("artigo definido masculino", "o"),
    "la": FunctionalEntry("artigo definido feminino", "a"),
    "les": FunctionalEntry("artigo definido plural", "os; as"),
    "l’": FunctionalEntry("artigo definido elidido", "o; a"),
    "l'": FunctionalEntry("artigo definido elidido", "o; a"),
    "un": FunctionalEntry("artigo indefinido masculino", "um"),
    "une": FunctionalEntry("artigo indefinido feminino", "uma"),
    "des": FunctionalEntry("artigo indefinido/contraído plural", "uns; umas; dos; das"),
    "du": FunctionalEntry("artigo contraído/partitivo masculino", "do; de"),
    "de la": FunctionalEntry("artigo partitivo feminino", "da; de"),
    "au": FunctionalEntry("artigo contraído masculino", "ao; no"),
    "aux": FunctionalEntry("artigo contraído plural", "aos; às; nos; nas"),
    "je": FunctionalEntry("pronome pessoal", "eu"),
    "j’": FunctionalEntry("pronome pessoal", "eu"),
    "j'": FunctionalEntry("pronome pessoal", "eu"),
    "tu": FunctionalEntry("pronome pessoal", "tu; você"),
    "il": FunctionalEntry("pronome pessoal", "ele"),
    "elle": FunctionalEntry("pronome pessoal", "ela"),
    "on": FunctionalEntry("pronome pessoal indefinido", "a gente; nós; se"),
    "nous": FunctionalEntry("pronome pessoal", "nós"),
    "vous": FunctionalEntry("pronome pessoal", "você; vocês"),
    "ils": FunctionalEntry("pronome pessoal", "eles"),
    "elles": FunctionalEntry("pronome pessoal", "elas"),
    "moi": FunctionalEntry("pronome pessoal tônico", "eu; mim"),
    "toi": FunctionalEntry("pronome pessoal tônico", "tu; você; ti"),
    "lui": FunctionalEntry("pronome pessoal", "lhe; ele"),
    "eux": FunctionalEntry("pronome pessoal tônico", "eles"),
    "ce": FunctionalEntry("pronome/adjetivo demonstrativo masculino", "este; esse; isso"),
    "cet": FunctionalEntry("adjetivo demonstrativo masculino", "este; esse"),
    "cette": FunctionalEntry("adjetivo demonstrativo feminino", "esta; essa"),
    "ces": FunctionalEntry("adjetivo demonstrativo plural", "estes; esses; estas; essas"),
    "c’": FunctionalEntry("pronome demonstrativo elidido", "isso; isto"),
    "c'": FunctionalEntry("pronome demonstrativo elidido", "isso; isto"),
    "ça": FunctionalEntry("pronome demonstrativo", "isso; isto"),
    "cela": FunctionalEntry("pronome demonstrativo", "isso; aquilo"),
    "se": FunctionalEntry("pronome reflexivo", "se"),
    "s’": FunctionalEntry("pronome reflexivo elidido", "se"),
    "s'": FunctionalEntry("pronome reflexivo elidido", "se"),
    "me": FunctionalEntry("pronome pessoal oblíquo", "me"),
    "m’": FunctionalEntry("pronome pessoal elidido", "me"),
    "m'": FunctionalEntry("pronome pessoal elidido", "me"),
    "te": FunctionalEntry("pronome pessoal oblíquo", "te"),
    "t’": FunctionalEntry("pronome pessoal elidido", "te"),
    "t'": FunctionalEntry("pronome pessoal elidido", "te"),
    "y": FunctionalEntry("pronome adverbial", "lá; ali; nisso"),
    "en": FunctionalEntry("preposição / pronome adverbial", "em; disso; de lá"),
    "mon": FunctionalEntry("pronome possessivo masculino", "meu"),
    "ma": FunctionalEntry("pronome possessivo feminino", "minha"),
    "mes": FunctionalEntry("pronome possessivo plural", "meus; minhas"),
    "ton": FunctionalEntry("pronome possessivo masculino", "teu; seu"),
    "ta": FunctionalEntry("pronome possessivo feminino", "tua; sua"),
    "tes": FunctionalEntry("pronome possessivo plural", "teus; tuas; seus; suas"),
    "son": FunctionalEntry("pronome possessivo masculino", "seu; dele; dela"),
    "sa": FunctionalEntry("pronome possessivo feminino", "sua; dele; dela"),
    "ses": FunctionalEntry("pronome possessivo plural", "seus; suas"),
    "notre": FunctionalEntry("pronome possessivo", "nosso; nossa"),
    "nos": FunctionalEntry("pronome possessivo plural", "nossos; nossas"),
    "votre": FunctionalEntry("pronome possessivo", "seu; sua; vosso"),
    "vos": FunctionalEntry("pronome possessivo plural", "seus; suas"),
    "leur": FunctionalEntry("pronome possessivo/pessoal", "seu; sua; lhes"),
    "leurs": FunctionalEntry("pronome possessivo plural", "seus; suas"),
    "qui": FunctionalEntry("pronome relativo/interrogativo", "que; quem"),
    "que": FunctionalEntry("conjunção / pronome relativo", "que"),
    "qu’": FunctionalEntry("conjunção / pronome elidido", "que"),
    "qu'": FunctionalEntry("conjunção / pronome elidido", "que"),
    "où": FunctionalEntry("advérbio / pronome relativo", "onde; em que"),
    "dont": FunctionalEntry("pronome relativo", "cujo; do qual; de que"),
    "de": FunctionalEntry("preposição", "de"),
    "d’": FunctionalEntry("preposição elidida", "de"),
    "d'": FunctionalEntry("preposição elidida", "de"),
    "à": FunctionalEntry("preposição", "a; em; para"),
    "dans": FunctionalEntry("preposição", "em; dentro de"),
    "sur": FunctionalEntry("preposição", "sobre; em cima de"),
    "sous": FunctionalEntry("preposição", "sob; debaixo de"),
    "avec": FunctionalEntry("preposição", "com"),
    "sans": FunctionalEntry("preposição", "sem"),
    "pour": FunctionalEntry("preposição", "para; por"),
    "par": FunctionalEntry("preposição", "por; através de"),
    "chez": FunctionalEntry("preposição", "na casa de; em"),
    "entre": FunctionalEntry("preposição", "entre"),
    "vers": FunctionalEntry("preposição", "em direção a; por volta de"),
    "après": FunctionalEntry("preposição / advérbio", "após; depois de"),
    "avant": FunctionalEntry("preposição / advérbio", "antes de; antes"),
    "avant de": FunctionalEntry("locução prepositiva", "antes de"),
    "près de": FunctionalEntry("locução prepositiva", "perto de"),
    "auprès de": FunctionalEntry("locução prepositiva", "junto de; perto de"),
    "contre": FunctionalEntry("preposição", "contra"),
    "depuis": FunctionalEntry("preposição / advérbio", "desde; há"),
    "pendant": FunctionalEntry("preposição", "durante"),
    "et": FunctionalEntry("conjunção", "e"),
    "ou": FunctionalEntry("conjunção", "ou"),
    "mais": FunctionalEntry("conjunção", "mas; porém"),
    "donc": FunctionalEntry("conjunção", "portanto; então"),
    "car": FunctionalEntry("conjunção", "pois; porque"),
    "parce": FunctionalEntry("conjunção", "porque"),
    "quand": FunctionalEntry("conjunção / advérbio", "quando"),
    "comme": FunctionalEntry("conjunção / preposição", "como"),
    "si": FunctionalEntry("conjunção / advérbio", "se; tão"),
    "ne": FunctionalEntry("advérbio de negação", "não"),
    "n’": FunctionalEntry("advérbio de negação elidido", "não"),
    "n'": FunctionalEntry("advérbio de negação elidido", "não"),
    "pas": FunctionalEntry("advérbio de negação", "não"),
    "plus": FunctionalEntry("advérbio", "mais; não mais"),
    "moins": FunctionalEntry("advérbio", "menos"),
    "très": FunctionalEntry("advérbio", "muito"),
    "trop": FunctionalEntry("advérbio", "demais; muito"),
    "bien": FunctionalEntry("advérbio", "bem; muito"),
    "mal": FunctionalEntry("advérbio / substantivo masculino", "mal"),
    "tôt": FunctionalEntry("advérbio", "cedo"),
    "tard": FunctionalEntry("advérbio", "tarde"),
    "ici": FunctionalEntry("advérbio", "aqui"),
    "là": FunctionalEntry("advérbio", "lá; aí"),
    "aujourd’hui": FunctionalEntry("advérbio", "hoje; atualmente"),
    "aujourd'hui": FunctionalEntry("advérbio", "hoje; atualmente"),
    "demain": FunctionalEntry("advérbio", "amanhã"),
    "hier": FunctionalEntry("advérbio", "ontem"),
    "toujours": FunctionalEntry("advérbio", "sempre; ainda"),
    "jamais": FunctionalEntry("advérbio", "nunca; jamais"),
    "souvent": FunctionalEntry("advérbio", "frequentemente; muitas vezes"),
    "aussi": FunctionalEntry("advérbio", "também; tão"),
    "même": FunctionalEntry("advérbio / adjetivo", "mesmo; até"),
    "encore": FunctionalEntry("advérbio", "ainda; de novo"),
    "déjà": FunctionalEntry("advérbio", "já"),
    "maintenant": FunctionalEntry("advérbio", "agora"),
    "tout": FunctionalEntry("adjetivo / pronome / advérbio", "tudo; todo; totalmente"),
    "tous": FunctionalEntry("adjetivo / pronome plural", "todos"),
    "toute": FunctionalEntry("adjetivo feminino", "toda"),
    "toutes": FunctionalEntry("adjetivo feminino plural", "todas"),
    "être": FunctionalEntry("verbo irregular — infinitivo: être", "ser; estar"),
    "suis": FunctionalEntry("verbo irregular — infinitivo: être", "sou; estou"),
    "es": FunctionalEntry("verbo irregular — infinitivo: être", "és; estás; é"),
    "est": FunctionalEntry("verbo irregular — infinitivo: être", "é; está"),
    "sommes": FunctionalEntry("verbo irregular — infinitivo: être", "somos; estamos"),
    "êtes": FunctionalEntry("verbo irregular — infinitivo: être", "são; estão; sois"),
    "sont": FunctionalEntry("verbo irregular — infinitivo: être", "são; estão"),
    "était": FunctionalEntry("verbo irregular — infinitivo: être", "era; estava"),
    "sera": FunctionalEntry("verbo irregular — infinitivo: être", "será; estará"),
    "n’est pas": FunctionalEntry("verbo irregular — infinitivo: être", "não é; não está"),
    "n'est pas": FunctionalEntry("verbo irregular — infinitivo: être", "não é; não está"),
    "avoir": FunctionalEntry("verbo irregular — infinitivo: avoir", "ter; haver"),
    "ai": FunctionalEntry("verbo irregular — infinitivo: avoir", "tenho; hei"),
    "as": FunctionalEntry("verbo irregular — infinitivo: avoir", "tens; tem"),
    "a": FunctionalEntry("verbo irregular — infinitivo: avoir", "tem; há"),
    "avons": FunctionalEntry("verbo irregular — infinitivo: avoir", "temos"),
    "avez": FunctionalEntry("verbo irregular — infinitivo: avoir", "têm; tendes"),
    "ont": FunctionalEntry("verbo irregular — infinitivo: avoir", "têm"),
    "avait": FunctionalEntry("verbo irregular — infinitivo: avoir", "tinha; havia"),
    "n’a pas": FunctionalEntry("verbo irregular — infinitivo: avoir", "não tem"),
    "n'a pas": FunctionalEntry("verbo irregular — infinitivo: avoir", "não tem"),
    "il y a": FunctionalEntry("expressão verbal — infinitivo: y avoir", "há; existe; faz"),
    "vais": FunctionalEntry("verbo irregular — infinitivo: aller", "vou"),
    "va": FunctionalEntry("verbo irregular — infinitivo: aller", "vai"),
    "allons": FunctionalEntry("verbo irregular — infinitivo: aller", "vamos"),
    "vont": FunctionalEntry("verbo irregular — infinitivo: aller", "vão"),
    "fais": FunctionalEntry("verbo irregular — infinitivo: faire", "faço; fazes"),
    "fait": FunctionalEntry("verbo irregular — infinitivo: faire", "faz; feito"),
    "font": FunctionalEntry("verbo irregular — infinitivo: faire", "fazem"),
    "peux": FunctionalEntry("verbo irregular — infinitivo: pouvoir", "posso; podes"),
    "peut": FunctionalEntry("verbo irregular — infinitivo: pouvoir", "pode"),
    "peuvent": FunctionalEntry("verbo irregular — infinitivo: pouvoir", "podem"),
    "veux": FunctionalEntry("verbo irregular — infinitivo: vouloir", "quero; queres"),
    "veut": FunctionalEntry("verbo irregular — infinitivo: vouloir", "quer"),
    "veulent": FunctionalEntry("verbo irregular — infinitivo: vouloir", "querem"),
    "dois": FunctionalEntry("verbo irregular — infinitivo: devoir", "devo; deves"),
    "doit": FunctionalEntry("verbo irregular — infinitivo: devoir", "deve"),
    "devons": FunctionalEntry("verbo irregular — infinitivo: devoir", "devemos; precisamos"),
    "doivent": FunctionalEntry("verbo irregular — infinitivo: devoir", "devem"),
    "faut": FunctionalEntry("verbo irregular — infinitivo: falloir", "é necessário; precisa"),
}


def is_context_free_expression(french_text: str) -> bool:
    normalized = french_text.strip().casefold()
    if normalized in CONTEXT_FREE_EXPRESSIONS:
        return True
    word_count = len(normalized.split())
    if word_count <= 4 and normalized.endswith(("!", "?")):
        return True
    return False


def tokenize_french_sentence(sentence_fr: str, highlighted_segment: str) -> list[str]:
    preserved_units: list[str] = []
    cleaned_target = highlighted_segment.strip()
    if " " in cleaned_target or "’" in cleaned_target or "'" in cleaned_target:
        preserved_units.append(cleaned_target)
    for unit in MULTIWORD_UNITS:
        if unit.casefold() != cleaned_target.casefold():
            preserved_units.append(unit)

    ordered_units = sorted(preserved_units, key=len, reverse=True)
    unit_patterns = [re.escape(unit) for unit in ordered_units if unit]
    word_pattern = r"[A-Za-zÀ-ÖØ-öø-ÿŒœ]+(?:['’\-][A-Za-zÀ-ÖØ-öø-ÿŒœ]+)*['’]?"
    combined = "|".join([*unit_patterns, word_pattern])
    raw_matches = re.findall(combined, sentence_fr, flags=re.IGNORECASE)

    tokens: list[str] = []
    target_lower = cleaned_target.casefold()
    known_multiwords = {u.casefold() for u in MULTIWORD_UNITS}

    for raw_token in raw_matches:
        token_lower = raw_token.casefold()
        if token_lower == target_lower or token_lower in known_multiwords:
            tokens.append(raw_token)
            continue
        tokens.extend(_split_elision(raw_token))
    return tokens


def _split_elision(token: str) -> list[str]:
    lower_token = token.casefold()
    for prefix in ELIDED_PREFIXES:
        if lower_token.startswith(prefix) and len(token) > len(prefix):
            prefix_len = len(prefix)
            return [token[:prefix_len], token[prefix_len:]]
    return [token]
