"""Load database settings without displaying credentials."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class DatabaseSettings:
    host: str
    port: int
    name: str
    user: str
    password: str = field(repr=False)

    @classmethod
    def load(cls, env_file: Path = PROJECT_ROOT / ".env") -> "DatabaseSettings":
        # Environment settings override the file; keep ${...} in passwords literal.
        values = {**dotenv_values(env_file, interpolate=False), **os.environ}
        required = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
        missing = [name for name in required if not values.get(name)]
        if missing:
            raise ValueError("Missing database settings: " + ", ".join(missing))
        try:
            port = int(values.get("DB_PORT", "5432"))
        except (ValueError, TypeError):
            raise ValueError("DB_PORT must be an integer") from None
        if not 1 <= port <= 65535:
            raise ValueError("DB_PORT must be between 1 and 65535")
        return cls(values["DB_HOST"], port, values["DB_NAME"],
                   values["DB_USER"], values["DB_PASSWORD"])

    def connection_parameters(self) -> dict:
        return {
            "host": self.host, "port": self.port, "dbname": self.name,
            "user": self.user, "password": self.password, "connect_timeout": 10,
        }
