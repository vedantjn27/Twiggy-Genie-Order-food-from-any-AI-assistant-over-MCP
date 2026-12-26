"""Fill an empty JWT_SECRET in .env without displaying or replacing an existing secret."""

import re
import secrets
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def main() -> None:
    if not ENV_PATH.is_file():
        raise SystemExit("Copy .env.example to .env first.")
    content = ENV_PATH.read_text(encoding="utf-8")
    matches = list(re.finditer(r"^JWT_SECRET=(.*)$", content, flags=re.MULTILINE))
    if len(matches) != 1:
        raise SystemExit("Expected exactly one JWT_SECRET entry in .env; no changes made.")
    if matches[0].group(1).strip().strip("\"'"):
        print("JWT_SECRET is already populated; no changes made.")
        return
    secret = secrets.token_urlsafe(64)
    content = content[: matches[0].start()] + f"JWT_SECRET={secret}" + content[matches[0].end() :]
    ENV_PATH.write_text(content, encoding="utf-8")
    print("Generated JWT_SECRET in backend/.env. The value was not displayed.")


if __name__ == "__main__":
    main()
