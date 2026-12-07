"""Optional local SQLite + memory mode, without Docker. Not a production substitute."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / "backend" / ".env"
if target.exists():
    print("backend/.env already exists; unchanged.")
else:
    target.write_text(
        f"APP_ENV=development\nDATABASE_URL=sqlite:///./sentinel.db\nCACHE_BACKEND=memory\nJWT_SECRET={secrets.token_urlsafe(48)}\nCOOKIE_SECURE=false\nDEMO_PASSWORD=Sentinel@2026\n",
        encoding="utf-8",
    )
    print("Configured explicit SQLite + memory single-process development mode.")
