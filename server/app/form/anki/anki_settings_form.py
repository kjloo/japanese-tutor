from typing import override

from app.form.base_form import BaseForm
from app.model.anki.anki_settings import AnkiSettings, AnkiSource


class AnkiSettingsForm(BaseForm):
    def __init__(self, json_data: dict):
        config_id = json_data.get("id")
        self.id = None if config_id in (-1, None, "") else config_id
        self.name = json_data.get("name", "")
        self.deck_id = json_data.get("deck_id", -1)
        self.deck_name = json_data.get("deck_name", "")
        self.model_id = json_data.get("model_id", -1)
        self.model_name = json_data.get("model_name", "")
        self.settings = json_data.get("settings", {})
        self.source = AnkiSource(json_data.get("source", AnkiSource.MINING))
        self.is_default = json_data.get("is_default", False)
        super().__init__()

    def to_model(self) -> AnkiSettings:
        return AnkiSettings(
            id=self.id,
            name=self.name,
            deck_id=self.deck_id,
            deck_name=self.deck_name,
            model_id=self.model_id,
            model_name=self.model_name,
            source=self.source,
            settings=self.settings,
            is_default=self.is_default,
        )

    @override
    def _validate(self):
        if not isinstance(self.is_default, bool):
            raise TypeError("is_default must be a boolean.")
        if not self.name:
            raise ValueError("Configuration name is required.")
        if self.deck_id == -1:
            raise ValueError("Deck ID is required.")
        if not self.deck_name:
            raise ValueError("Deck name is required.")
        if self.model_id == -1:
            raise ValueError("Model ID is required.")
        if not self.model_name:
            raise ValueError("Model name is required.")
        if not self.settings:
            raise ValueError("Settings must not be empty.")

    def __repr__(self):
        return (
            f"AnkiConfig("
            f"id={self.id}, "
            f"name={self.name}, "
            f"deck_id={self.deck_id}, "
            f"deck_name={self.deck_name}, "
            f"model_id={self.model_id}, "
            f"model_name={self.model_name}, "
            f"settings={self.settings})"
        )
