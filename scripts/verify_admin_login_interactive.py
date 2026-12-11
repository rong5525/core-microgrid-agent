from __future__ import annotations

import getpass
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core_microgrid.db import Database  # noqa: E402


def main() -> None:
    password = getpass.getpass("coreadmin password to verify: ")
    database = Database(ROOT / "runtime" / "app.db")
    token = database.login("coreadmin", password)
    if not token:
        raise SystemExit("Login verification failed.")
    database.logout(token)
    print("coreadmin login verified; disposable verification session removed.")


if __name__ == "__main__":
    main()
