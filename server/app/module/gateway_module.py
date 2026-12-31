from pathlib import Path

from app.gateway.anki.anki_connect_gateway import AnkiConnectGateway
from app.gateway.anki.anki_gateway import AnkiGateway
from app.gateway.llm.configured_llm_gateway import ConfiguredLLMGateway
from app.gateway.llm.llm_gateway import LLMGateway
from app.gateway.s3.local_s3_gateway import LocalS3Gateway
from app.gateway.s3.s3_gateway import S3Gateway
from app.gateway.speech.configured_stt_gateway import ConfiguredSTTGateway
from app.gateway.speech.configured_tts_gateway import ConfiguredTTSGateway
from app.gateway.speech.mongo_voice_profile_gateway import MongoVoiceProfileGateway
from app.gateway.speech.stt_gateway import STTGateway
from app.gateway.speech.tts_gateway import TTSGateway
from app.gateway.speech.voice_profile_gateway import VoiceProfileGateway
from app.gateway.translation.azure_translation_gateway import AzureTranslationGateway
from app.gateway.translation.disabled_translation_gateway import (
    DisabledTranslationGateway,
)
from app.gateway.translation.libretranslate_gateway import LibreTranslateGateway
from app.gateway.translation.translation_gateway import TranslationGateway
from app.module.config.translation_config import TranslationConfig, TranslationProvider
from app.module.config_module import config
from app.module.llm_module import llm_config, llm_provider
from app.module.stt_module import stt_provider
from app.module.tts_module import tts_config, tts_provider

anki_gateway: AnkiGateway = AnkiConnectGateway(config.ANKI_SERVER_URL)
llm_gateway: LLMGateway = ConfiguredLLMGateway(llm_provider, llm_config)
stt_gateway: STTGateway = ConfiguredSTTGateway(stt_provider)
tts_gateway: TTSGateway = ConfiguredTTSGateway(tts_provider, tts_config)
voice_profile_gateway: VoiceProfileGateway = MongoVoiceProfileGateway()


def voice_media_gateway(root: Path) -> S3Gateway:
    return LocalS3Gateway(root)


def create_translation_gateway(settings: TranslationConfig) -> TranslationGateway:
    if settings.provider is TranslationProvider.AZURE and settings.azure_key:
        return AzureTranslationGateway(settings.azure_key, settings.azure_region)
    if (
        settings.provider is TranslationProvider.LIBRETRANSLATE
        and settings.libretranslate_url
    ):
        return LibreTranslateGateway(
            settings.libretranslate_url, settings.libretranslate_api_key
        )
    return DisabledTranslationGateway()


translation_gateway = create_translation_gateway(config.TRANSLATION_CONFIG)
