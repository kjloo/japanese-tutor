from app.repository.anki.anki_repository import AnkiRepository
from app.repository.anki.mongo_anki_repository import MongoAnkiRepository
from app.repository.word.mongo_word_repository import MongoWordRepository
from app.repository.word.word_repository import WordRepository

anki_repository: AnkiRepository = MongoAnkiRepository()
word_repository: WordRepository = MongoWordRepository()
