from mongoengine import DictField, EmbeddedDocument, StringField


class VoiceMoodDocument(EmbeddedDocument):
    id = StringField(required=True)
    mood = StringField(required=True)
    transcript = StringField(required=True)
    recipe = DictField(default=dict)
    original = StringField(required=True)
    reference = StringField(required=True)
