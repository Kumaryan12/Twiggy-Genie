"""Generate a local configuration once. Existing files are never overwritten."""

import base64
import os
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
password = secrets.token_hex(24)
base = f"postgresql+psycopg://twiggy:{password}@127.0.0.1"
values = {
    "DATABASE_URL": base + ":55432/twiggy",
    "TEST_DATABASE_URL": base + ":55433/twiggy_test",
    "GENIE_APPROVAL_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
    "JWT_SECRET": secrets.token_hex(48),
    "POSTGRES_PASSWORD": password,
}
with open(
    root / ".env", "x", opener=lambda path, flags: os.open(path, flags, 0o600)
) as out:
    for line in (root / ".env.example").read_text().splitlines():
        key = line.partition("=")[0]
        print(f"{key}={values[key]}" if key in values else line, file=out)
