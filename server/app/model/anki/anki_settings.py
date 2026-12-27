from enum import StrEnum

from mongoengine import BooleanField, DictField, Document, IntField, StringField


class AnkiSource(StrEnum):
    TTS = "tts"
    MINING = "mining"
    CHAT = "chat"


class AnkiSettings(Document):
    name = StringField(required=True, unique=True)
    deck_id = IntField(required=True)
    deck_name = StringField(required=True)
    model_id = IntField(required=True)
    model_name = StringField(required=True)
    source = StringField(
        choices=[source.value for source in AnkiSource], default=AnkiSource.MINING.value
    )
    settings = DictField()
    is_default = BooleanField(default=False)

    meta = {  # noqa: RUF012
        "collection": "anki_settings",
        "indexes": [
            {
                "fields": ["source"],
                "unique": True,
                "partialFilterExpression": {"is_default": True},
            }
        ],
    }
