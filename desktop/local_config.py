"""Keep packaged local accounts and their signing/encryption keys across updates."""

import base64
import os
import secrets
import sqlite3
from pathlib import Path


def configure_local_install():
    import win32crypt

    folder = Path(os.environ["LOCALAPPDATA"]) / "Mimo" / "data"
    folder.mkdir(parents=True, exist_ok=True)
    # An older portable installation may already have its own database.
    previous = Path.cwd() / "mimo.db"
    db = previous if previous.is_file() else folder / "mimo.db"
    os.environ.setdefault("DATABASE_URL", "sqlite:///" + db.as_posix())
    missing = [key for key in ("JWT_SECRET_KEY", "SECRET_KEY") if not os.environ.get(key)]
    if not missing:
        return
    with sqlite3.connect(folder / "local-settings.sqlite") as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS keys (name TEXT PRIMARY KEY, value BLOB NOT NULL)")
        for name in missing:
            new = base64.urlsafe_b64encode(secrets.token_bytes(32))
            protected = win32crypt.CryptProtectData(new, "Mimo local server", None, None, None, 0)
            connection.execute("INSERT OR IGNORE INTO keys VALUES (?, ?)", (name, protected))
            (stored,) = connection.execute("SELECT value FROM keys WHERE name=?", (name,)).fetchone()
            _, clear = win32crypt.CryptUnprotectData(stored, None, None, None, 0)
            os.environ[name] = clear.decode("ascii")
