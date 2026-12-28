from dataclasses import dataclass, field


@dataclass
class VoiceProfileMigrationResult:
    created: int = 0
    skipped: int = 0
    uploaded: int = 0
    errors: list[str] = field(default_factory=list)
