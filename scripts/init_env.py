"""Generate URL-safe random container credentials. Never overwrite an existing environment."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / ".env"
if target.exists():
    print(".env already exists; unchanged.")
else:
    values = {
        key: secrets.token_urlsafe(48)
        for key in [
            "MYSQL_ROOT_PASSWORD",
            "MYSQL_PASSWORD",
            "REDIS_PASSWORD",
            "JWT_SECRET",
        ]
    }
    values.update(
        APP_ENV="development",
        COOKIE_SECURE="false",
        DEMO_PASSWORD="Sentinel@2026",
        VITE_SHOW_DEMO="true",
        WEB_PORT="8080",
    )
    target.write_text(
        "\n".join(f"{k}={v}" for k, v in values.items()) + "\n", encoding="utf-8"
    )
    print(
        "Generated .env with random credentials. Local demo credentials are documented in README."
    )
