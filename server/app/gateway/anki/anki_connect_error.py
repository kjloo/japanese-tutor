from app.util.exceptions import ServiceError


class AnkiConnectError(ServiceError):
    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(f"AnkiConnect error: {detail}")
