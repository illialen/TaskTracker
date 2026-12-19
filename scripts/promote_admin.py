"""Promote a registered account using trusted local access to the configured database."""

import argparse

from sqlalchemy import select

from app.database import SessionLocal
from app.models import User


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="Email of an existing registered account")
    email = parser.parse_args().email.strip().casefold()
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None or user.password_hash is None:
            parser.exit(1, "Register this account with a password first.\n")
        user.role = "admin"
    print("Administrator role assigned.")


if __name__ == "__main__":
    main()
