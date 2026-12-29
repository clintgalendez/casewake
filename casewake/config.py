import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, repr=False)
class Settings:
    database: Path
    intake: str
    reviewer: str
    auditor: str
    webhook: str
    provider_port: int = 8101

    def __post_init__(self) -> None:
        if not 1 <= self.provider_port <= 65535:
            raise ValueError("Invalid provider port")
        keys = (self.intake, self.reviewer, self.auditor, self.webhook)
        if len(set(keys)) != len(keys) or any(
            len(k) < 32 or not k.isascii() or not k.isprintable() or " " in k for k in keys
        ):
            raise ValueError("Configure four unique ASCII secrets of at least 32 characters")

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            Path(os.getenv("CASEWAKE_DB", "casewake.sqlite")),
            os.environ["INTAKE_TOKEN"],
            os.environ["REVIEWER_TOKEN"],
            os.environ["AUDITOR_TOKEN"],
            os.environ["WEBHOOK_SECRET"],
            int(os.getenv("PROVIDER_PORT", "8101")),
        )
