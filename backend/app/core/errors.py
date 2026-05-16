class WarRoomError(Exception):
    """Base application exception."""


class MissingCredentialError(WarRoomError):
    def __init__(self, provider: str, missing: list[str]) -> None:
        joined = ", ".join(missing)
        super().__init__(f"{provider} live sync is missing required credentials: {joined}")
        self.provider = provider
        self.missing = missing


class CitationValidationError(WarRoomError):
    pass

