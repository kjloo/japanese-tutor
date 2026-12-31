import importlib.resources as pkg_resources
import os
from pathlib import Path

import yaml

from app.module.config.anki_config import AnkiConfig
from app.module.config.llm_config import LLMConfig
from app.module.config.mongo_config import MongoConfig
from app.module.config.stt_config import STTConfig
from app.module.config.translation_config import TranslationConfig
from app.module.config.tts_config import TTSConfig
from app.module.logging_module import logging


def _load_yaml_config(env: str) -> dict:
    """
    Load configuration from a YAML file based on the environment.
    :param env: The environment name (e.g., 'development', 'testing', 'production').
    :return: A dictionary with the configuration data.
    """
    file_name = f"config-{env}.yaml"
    default_file_name = "config.yaml"

    try:
        with pkg_resources.files("app.resources").joinpath(file_name).open("r") as file:
            return yaml.safe_load(file)
    except FileNotFoundError:
        try:
            with pkg_resources.files("app.resources").joinpath(default_file_name).open(
                "r"
            ) as file:
                return yaml.safe_load(file)
        except FileNotFoundError:
            raise FileNotFoundError(
                "Neither environment-specific nor default configuration file found."
            )


def _get_env() -> str:
    """
    Get the current environment from the environment variable.
    :return: The environment name (e.g., 'development', 'testing', 'production').
    """
    env = os.getenv("ENV", "local")
    if env not in ["local", "development", "testing", "production"]:
        raise ValueError("Invalid environment specified.")
    return env


env = _get_env()
config = _load_yaml_config(env)
app_dir = Path(str(pkg_resources.files("app"))).resolve()
repo_root = next(
    (directory for directory in app_dir.parents if (directory / "Makefile").is_file()),
    app_dir.parent,
)


class BaseConfig:
    """
    Base configuration with default settings.
    """

    TESTING = False

    LOG_LEVEL = "INFO"
    ANKI_SERVER_URL = AnkiConfig(config).get_server_url()
    ANKI_FIELD_NAME = "Kanji"
    MONGO_CONFIG = MongoConfig(config)
    LLM_CONFIG = LLMConfig(config)
    LLM_CONFIG.validate()
    TTS_CONFIG = TTSConfig(config, repo_root)
    STT_CONFIG = STTConfig(config)
    STT_CONFIG.validate()
    TRANSLATION_CONFIG = TranslationConfig()


class LocalConfig(BaseConfig):
    """
    Local-specific configuration.
    """

    LOG_LEVEL = "DEBUG"


class DevelopmentConfig(BaseConfig):
    """
    Development-specific configuration.
    """


class TestingConfig(BaseConfig):
    """
    Testing-specific configuration.
    """

    TESTING = True


class ProductionConfig(BaseConfig):
    """
    Production-specific configuration.
    """


# Configuration mapping for different environments
config_map: dict[str, BaseConfig] = {
    "local": LocalConfig,
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}

logging.info(f"Current environment: {env}")
config = config_map[env]
