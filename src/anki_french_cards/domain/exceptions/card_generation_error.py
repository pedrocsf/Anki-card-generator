class CardGenerationError(Exception):
    pass


class EmptyTermListError(CardGenerationError):
    pass


class InvalidLexicalAnalysisError(CardGenerationError):
    pass


class LexicalProviderError(CardGenerationError):
    pass


class AudioSynthesisError(CardGenerationError):
    pass


class PackageExportError(CardGenerationError):
    pass


class AnkiConnectError(CardGenerationError):
    pass

