class DuplicateAnkiNoteError(Exception):
    def __init__(self, *, media_may_remain: bool = False):
        message = (
            "A matching Anki card already exists. You can update it in the exporter."
        )
        if media_may_remain:
            message += " An uploaded audio file may remain in Anki."
        super().__init__(message)
