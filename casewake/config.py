import os
from dataclasses import dataclass, field
from pathlib import Path
from secrets import token_hex


@dataclass(frozen=True, repr=False)
class Settings:
    database: Path
    intake: str
    reviewer: str
    auditor: str
    webhook: str
    provider_port: int = 8101
    provider_token: str = field(default_factory=token_hex)

    def __post_init__(self) -> None:
        if not 1 <= self.provider_port <= 65535:
            raise ValueError("Invalid provider port")
        keys = (self.intake, self.reviewer, self.auditor, self.webhook, self.provider_token)
        if len(set(keys)) != len(keys) or any(
            len(k) < 32 or not k.isascii() or not k.isprintable() or " " in k for k in keys
        ):
            raise ValueError("Configure five unique ASCII secrets of at least 32 characters")

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            Path(os.getenv("CASEWAKE_DB", "casewake.sqlite")),
            os.environ["INTAKE_TOKEN"],
            os.environ["REVIEWER_TOKEN"],
            os.environ["AUDITOR_TOKEN"],
            os.environ["WEBHOOK_SECRET"],
            int(os.getenv("PROVIDER_PORT", "8101")),
            os.environ["PROVIDER_TOKEN"],
        )


if __name__ == "__main__":
    # Exclusive creation protects existing local settings during concurrent starts.
    with Path(".env").open("x") as output:
        for key in (
            "INTAKE_TOKEN",
            "REVIEWER_TOKEN",
            "AUDITOR_TOKEN",
            "WEBHOOK_SECRET",
            "PROVIDER_TOKEN",
        ):
            print(f"{key}={token_hex()}", file=output)
