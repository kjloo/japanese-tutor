from app.util.exceptions import ServiceError


class AnkiDuplicateNoteError(ServiceError):
    def __init__(self, detail: str, *, confirmed: bool = False):
        self.confirmed = confirmed
        super().__init__(detail)
