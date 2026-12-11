import logging
from typing import Literal

from pydantic import BaseModel, SecretStr


class LoggingConfig(BaseModel):
    level_name: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @property
    def level(self) -> int:
        return logging.getLevelNamesMapping()[self.level_name]


class AppConfig(BaseModel):
    debug: bool = True
    logging: LoggingConfig = LoggingConfig()
    token: SecretStr = SecretStr("")
