from typing import ClassVar

from mongoengine import Document, EmbeddedDocumentListField, StringField

from app.model.speech.voice_mood_document import VoiceMoodDocument


class VoiceProfileDocument(Document):
    id = StringField(primary_key=True)
    name = StringField(required=True)
    japanese_name = StringField(default="")
    avatar = StringField(default=None)
    moods = EmbeddedDocumentListField(VoiceMoodDocument, default=list)

    meta: ClassVar[dict] = {
        "collection": "voice_profiles",
        "auto_create_index": False,
        "indexes": [
            {
                "fields": ["name"],
                "unique": True,
                "partialFilterExpression": {"name": {"$gt": ""}},
            }
        ],
    }
