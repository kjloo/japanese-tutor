from mongoengine import Document, ObjectIdField, StringField

from app.model.anki.anki_source import AnkiSource


class AnkiDefaultDocument(Document):
    source = StringField(
        primary_key=True, choices=[source.value for source in AnkiSource]
    )
    config_id = ObjectIdField(null=True)

    meta = {"collection": "anki_defaults"}  # noqa: RUF012
