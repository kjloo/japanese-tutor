import os
from enum import StrEnum


class STTProviderType(StrEnum):
    FASTER_WHISPER = "faster-whisper"
    NONE = "none"

    @classmethod
    def parse(cls, value: object) -> "STTProviderType":
        if value is None:
            return cls.NONE
        if isinstance(value, str):
            try:
                return cls(value.strip().lower())
            except ValueError:
                pass
        allowed = ", ".join(cls)
        raise ValueError(
            f"STT_PROVIDER must be one of: {allowed}. "
            "Set it in the environment or stt.provider in YAML."
        )


class STTConfig:
    def __init__(self, config: dict):
        """
        Initialize the STTConfig class by loading configuration from a YAML file.

        :param config: The configuration dictionary from YAML.
        """
        stt_config = config.get("stt", {})

        self.provider = STTProviderType.parse(
            os.getenv("STT_PROVIDER", stt_config.get("provider"))
        )
        self.model = os.getenv("STT_MODEL", stt_config.get("model", "small"))
        self.device = os.getenv("STT_DEVICE", stt_config.get("device", "auto"))
        self.compute_type = os.getenv(
            "STT_COMPUTE_TYPE", stt_config.get("compute_type", "int8")
        )

    @property
    def enabled(self) -> bool:
        return self.provider is not STTProviderType.NONE

    def validate(self) -> bool:
        """Raise on invalid configuration for the selected provider."""
        if self.enabled and not str(self.model).strip():
            raise ValueError("STT_MODEL must be a non-empty model name or path.")
        return True
