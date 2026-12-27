from app.gateway.speech.faster_whisper_provider import FasterWhisperProvider
from app.module.config.stt_config import STTProviderType
from app.module.config_module import config
from app.module.logging_module import logger

stt_config = config.STT_CONFIG

stt_provider = None
if stt_config.provider is STTProviderType.FASTER_WHISPER:
    stt_provider = FasterWhisperProvider(
        model=stt_config.model,
        device=stt_config.device,
        compute_type=stt_config.compute_type,
    )
    logger.info("✅ STT Gateway initialized with provider: faster-whisper")
